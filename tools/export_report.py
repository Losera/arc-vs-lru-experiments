"""Export the two Obsidian notes locally. Requires Pandoc, XeLaTeX, Poppler and Arial."""
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parent
PREFIX = "CS375 - Adaptive Caching - "
FONTS = Path(os.environ.get("ARIAL_DIR", Path.home() / "wine-fl/drive_c/windows/Fonts"))
HEADER = r"""
\documentclass[letterpaper,12pt]{article}
\usepackage[letterpaper,left=0.93in,right=0.93in,top=0.93in,bottom=0.89in,headheight=25pt,headsep=14pt,footskip=28pt]{geometry}
\usepackage{fontspec,graphicx,longtable,booktabs,array,xcolor,titlesec,fancyhdr,enumitem}
\usepackage{hyperref}
\setmainfont{arial.ttf}[Path=./,Ligatures=TeX,BoldFont=arialbd.ttf,ItalicFont=ariali.ttf,BoldItalicFont=arialbi.ttf]
\definecolor{ink}{HTML}{142D42}
\definecolor{accent}{HTML}{05685F}
\definecolor{muted}{HTML}{425566}
\hypersetup{colorlinks=true,urlcolor=accent,linkcolor=ink,pdftitle={%TITLE%},pdfauthor={%AUTHOR%}}
\pagestyle{fancy}
\fancyhf{}
\fancyhead[L]{\color{accent}\bfseries CS375}
\fancyhead[R]{\color{muted}Design and Analysis of Computer Algorithms}
\fancyfoot[L]{\color{muted}%LABEL%}
\fancyfoot[R]{\color{ink}\thepage}
\renewcommand{\headrulewidth}{0.6pt}
\renewcommand{\headrule}{\hbox to\headwidth{\color{accent}\leaders\hrule height \headrulewidth\hfill}}
\titleformat{\section}{\normalfont\bfseries\color{ink}}{}{0pt}{}
\titleformat{\subsection}{\normalfont\bfseries\color{accent}}{}{0pt}{}
\titleformat{\subsubsection}{\normalfont\bfseries\color{ink}}{}{0pt}{}
\titlespacing*{\section}{0pt}{0pt}{4pt}
\titlespacing*{\subsection}{0pt}{6pt}{2pt}
\titlespacing*{\subsubsection}{0pt}{4pt}{1pt}
\newcommand{\tightlist}{\setlength{\itemsep}{2pt}\setlength{\parskip}{0pt}}
\setlist[itemize]{leftmargin=1.4em,topsep=3pt,label=\textbullet}
\setlength{\parindent}{0pt}
\setlength{\parskip}{6pt}
\setlength{\LTpre}{2pt}
\setlength{\LTpost}{3pt}
\setlength{\tabcolsep}{10pt}
\renewcommand{\arraystretch}{1.15}

\newcounter{none}
\setcounter{secnumdepth}{-1}
\raggedright
\raggedbottom
\begin{document}
"""


def command(args, directory, text=None):
    p = subprocess.run(args, cwd=directory, input=text, text=True, stdout=subprocess.PIPE,
                       stderr=subprocess.STDOUT)
    if p.returncode:
        raise RuntimeError(p.stdout[-2000:])
    return p.stdout


def export(kind, dest):
    name = PREFIX + kind
    raw = (ROOT / (name + ".md")).read_text()
    body = raw.split("\n---\n", 1)[1].split("<!-- vault-navigation -->")[0]
    title = "LRU and ARC Under Changing Request Patterns"
    author = "Juan Naranjo" if kind == "Report" else ""
    label = "Juan Naranjo   /   LRU and ARC" if author else "Writing template   /   LRU and ARC"
    header = HEADER.replace("%TITLE%", title if author else kind).replace("%LABEL%", label).replace("%AUTHOR%", author)
    sections = body.split("<!-- page -->")
    pages = []
    for section in sections:
        tex = command(["pandoc", "-f", "markdown-implicit_figures-raw_tex-smart", "-t", "latex-smart", "--wrap=none"],
                      ROOT, section.strip())
        tex = re.sub(r"^.*\\includegraphics.*\{(Worked/measured/[a-z0-9]+\.png)\}.*$",
                     r"\\includegraphics[width=\\linewidth]{\1}", tex, flags=re.M)
        pages.append(tex)
    source = header + "\n\\newpage\n".join(pages) + "\n\\end{document}\n"
    (dest / "paper.tex").write_text(source)
    for _ in range(2):
        log = command(["xelatex", "-no-shell-escape", "-halt-on-error", "-interaction=nonstopmode",
                       "paper.tex"], dest)
    problems = [line for line in (dest / "paper.log").read_text().splitlines()
                if "Overfull" in line or "Missing character" in line]
    if problems:
        raise ValueError(problems)
    pdf = dest / "paper.pdf"
    info = command(["pdfinfo", pdf], dest)
    n = int(re.search(r"Pages:\s+(\d+)", info)[1])
    fonts = command(["pdffonts", pdf], dest).splitlines()[2:]
    if n != len(sections) or not 4 <= n <= 6:
        print(command(["pdftotext", "-layout", pdf, "-"], dest).split("\f")[1][:400])
        raise ValueError(f"{name} rendered {n} pages for {len(sections)} planned pages")
    if not fonts or any("Arial" not in line or "yes" != line.split()[-5] for line in fonts):
        raise ValueError(fonts)
    shutil.copyfile(pdf, ROOT / (name + ".pdf"))
    print(name, n, "pages, embedded Arial")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as work:
        dest = Path(work)
        for font in ("arial.ttf", "arialbd.ttf", "ariali.ttf", "arialbi.ttf"):
            path = FONTS / font
            if not path.is_file():
                raise SystemExit("Set ARIAL_DIR to the directory containing " + font)
            (dest / font).symlink_to(path.resolve())
        (dest / "Worked").symlink_to(ROOT / "Worked", target_is_directory=True)
        if subprocess.run(["kpsewhich", "-engine=xetex", "xelatex.fmt"], stdout=subprocess.DEVNULL).returncode:
            command(["xetex", "-ini", "-no-shell-escape", "-interaction=nonstopmode", "-halt-on-error",
                     "-jobname=xelatex", "-progname=xelatex", "*xelatex.ini"], dest)
        for document in ("Report", "Writing Template"):
            export(document, dest)
