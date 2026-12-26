%% cumcm.cls — Universal CUMCM National-Award Calibrated XeLaTeX Document Class
%% Calibrated directly against national-award CUMCM A/B/C/D/E showcase papers
%% and aligned with the latest official CUMCM electronic-submission standard:
%%   - A4 paper, 23mm/24mm calibrated margins, 12pt (小四) SimSun + Times New Roman, 1.22x line spacing
%%   - Standalone Page 1 (Title + Abstract + Keywords), NO Table of Contents,
%%     NO Commitment Letter / Numbering Page in electronic paper body
%%   - Centered SimHei Level-1 headings (Chinese numerals by default, [arabicsec] optional)
%%   - Booktabs three-line tables, longtable auto-continuation, theorem/proof with hollow QED
%%   - Mandatory AI Tool Usage Declaration (\aideclaration) & GB/T 7714 References environment

\NeedsTeXFormat{LaTeX2e}
\ProvidesClass{cumcm}[CUMCM Standard XeLaTeX Class]

\newif\if@cumcm@arabicsec\@cumcm@arabicsecfalse
\newif\if@cumcm@bwprint\@cumcm@bwprintfalse

\DeclareOption{arabicsec}{\@cumcm@arabicsectrue}
\DeclareOption{bwprint}{\@cumcm@bwprinttrue}
\DeclareOption*{\PassOptionsToClass{\CurrentOption}{article}}
\ProcessOptions\relax

\PassOptionsToPackage{numbers,sort&compress}{natbib}
\LoadClass[a4paper,12pt]{article}

\RequirePackage{ifxetex}
\RequireXeTeX
\ifxetex\else
  \ClassError{cumcm}{Must compile with XeLaTeX}{Run xelatex instead of pdflatex.}
\fi

% Core Chinese & layout packages (calibrated to CUMCM national-award page density)
\RequirePackage[UTF8,fontset=none,heading=true,zihao=-4,linespread=1.22]{ctex}
\RequirePackage{geometry}
\geometry{a4paper,top=23mm,bottom=23mm,left=24mm,right=24mm}

% Western & CJK fonts: SimSun + SimHei + KaiTi + FangSong + Times New Roman
\RequirePackage{fontspec}
\setmainfont{Times New Roman}
\setsansfont{Arial}
\setmonofont{Consolas}[Scale=0.90]
\IfFontExistsTF{SimSun}{
  \setCJKmainfont{SimSun}[BoldFont=SimHei,BoldFeatures={FakeBold=1.1},ItalicFont=KaiTi]
  \setCJKsansfont{SimHei}[AutoFakeBold=1.4]
  \setCJKmonofont{FangSong}
  \setCJKfamilyfont{zhsong}{SimSun}[AutoFakeBold=2.0]
  \setCJKfamilyfont{zhhei}{SimHei}[AutoFakeBold=1.4]
  \setCJKfamilyfont{zhkai}{KaiTi}[AutoFakeBold=1.5]
  \setCJKfamilyfont{zhfs}{FangSong}[AutoFakeBold=1.5]
  \providecommand{\songti}{\CJKfamily{zhsong}}
  \providecommand{\heiti}{\CJKfamily{zhhei}}
  \providecommand{\kaishu}{\CJKfamily{zhkai}}
  \providecommand{\fangsong}{\CJKfamily{zhfs}}
}{}

% Math & Theorem packages
\RequirePackage{amsmath,amssymb,amsfonts,bm,mathtools,amsthm}
\RequirePackage{xcolor}
\RequirePackage{graphicx,float}
\RequirePackage[section]{placeins}
\RequirePackage{booktabs,tabularx,longtable,multirow,array,makecell,colortbl,threeparttable}
\newcolumntype{Y}{>{\raggedright\arraybackslash}X}
\RequirePackage{caption,subcaption}
\RequirePackage{enumitem,indentfirst,calc,etoolbox}
\RequirePackage{algorithm,algpseudocode}
\RequirePackage{listings}
\RequirePackage[title,titletoc]{appendix}
\RequirePackage{xurl}

% Muted CUMCM academic palette for subtle accents (equations/links/code)
\definecolor{cumcmNavy}{HTML}{2B5C8F}
\definecolor{cumcmCoral}{HTML}{C8553D}
\definecolor{cumcmTeal}{HTML}{2E8B78}
\definecolor{cumcmSlate}{HTML}{4A5568}
\definecolor{cumcmLightBg}{HTML}{F7F9FB}
\definecolor{cumcmRuleGray}{HTML}{D0D7DE}

% Hyperref & Cleveref
\RequirePackage[
  pdfstartview=FitH,
  CJKbookmarks=true,
  bookmarksnumbered=true,
  bookmarksopen=true,
  colorlinks=true,
  allcolors=black,
  breaklinks=true
]{hyperref}
\RequirePackage[noabbrev,nameinlink]{cleveref}
\crefname{figure}{图}{图}
\crefname{table}{表}{表}
\crefname{equation}{式}{式}
\crefname{section}{第}{第}
\crefname{theorem}{定理}{定理}
\crefname{lemma}{引理}{引理}
\crefname{proposition}{命题}{命题}
\crefname{corollary}{推论}{推论}
\crefname{definition}{定义}{定义}
\crefname{algorithm}{算法}{算法}
\creflabelformat{equation}{(#2#1#3)}
\AtBeginDocument{%
  \providecommand{\crefrangeconjunction}{}%
  \providecommand{\crefpairconjunction}{}%
  \providecommand{\crefmiddleconjunction}{}%
  \providecommand{\creflastconjunction}{}%
  \providecommand{\crefpairgroupconjunction}{}%
  \providecommand{\crefmiddlegroupconjunction}{}%
  \providecommand{\creflastgroupconjunction}{}%
  \renewcommand{\crefrangeconjunction}{ 至 }%
  \renewcommand{\crefpairconjunction}{ 与 }%
  \renewcommand{\crefmiddleconjunction}{、}%
  \renewcommand{\creflastconjunction}{ 及 }%
  \renewcommand{\crefpairgroupconjunction}{ 与 }%
  \renewcommand{\crefmiddlegroupconjunction}{、}%
  \renewcommand{\creflastgroupconjunction}{ 及 }%
}

% Paragraph & Page style (NO header, centered Arabic page number in footer)
\setlength{\parindent}{2em}
\setlength{\parskip}{0pt}
\clubpenalty4000\widowpenalty4000
\pagestyle{plain}
\setlength{\footskip}{11mm}

% Section heading formatting calibrated to CUMCM national-award exemplars
\if@cumcm@arabicsec
  \ctexset{
    section = {
      format = \zihao{4}\heiti\bfseries\centering,
      aftername = \hspace{0.7em},
      beforeskip = 12pt plus 3pt minus 2pt,
      afterskip = 6pt plus 2pt minus 1pt,
    },
    subsection = {
      format = \zihao{-4}\heiti\bfseries\raggedright,
      aftername = \hspace{0.5em},
      beforeskip = 8pt plus 2pt minus 1pt,
      afterskip = 4pt plus 1pt,
    },
    subsubsection = {
      format = \zihao{-4}\heiti\bfseries\raggedright,
      aftername = \hspace{0.5em},
      beforeskip = 6pt plus 1pt,
      afterskip = 3pt plus 1pt,
    }
  }
\else
  \ctexset{
    section = {
      name = {,、},
      number = \chinese{section},
      format = \zihao{4}\heiti\bfseries\centering,
      aftername = \hspace{0.25em},
      beforeskip = 12pt plus 3pt minus 2pt,
      afterskip = 6pt plus 2pt minus 1pt,
    },
    subsection = {
      format = \zihao{-4}\heiti\bfseries\raggedright,
      aftername = \hspace{0.5em},
      beforeskip = 8pt plus 2pt minus 1pt,
      afterskip = 4pt plus 1pt,
    },
    subsubsection = {
      format = \zihao{-4}\heiti\bfseries\raggedright,
      aftername = \hspace{0.5em},
      beforeskip = 6pt plus 1pt,
      afterskip = 3pt plus 1pt,
    }
  }
\fi

% Float tuning to keep figures and tables tightly bound to text
\renewcommand*{\textfraction}{0.08}
\renewcommand*{\topfraction}{0.88}
\renewcommand*{\bottomfraction}{0.82}
\renewcommand*{\floatpagefraction}{0.82}
\setlength{\floatsep}{8pt plus 2pt minus 2pt}
\setlength{\textfloatsep}{10pt plus 2pt minus 2pt}
\setlength{\intextsep}{8pt plus 2pt minus 2pt}

% Graphics search paths
\DeclareGraphicsExtensions{.pdf,.png,.jpg}
\graphicspath{{figures/}{fig/}{images/}{./}}

% Captions: 5-hao (10.5pt) SongTi, bold label, quad separator, Table ABOVE / Figure BELOW
\DeclareCaptionFont{cumcmcap}{\zihao{5}\songti}
\DeclareCaptionFont{cumcmlab}{\zihao{5}\heiti\bfseries}
\DeclareCaptionFont{cumcmsub}{\zihao{-5}\songti}
\captionsetup[figure]{
  format=hang,
  labelsep=quad,
  font={cumcmcap},
  labelfont={cumcmlab},
  position=bottom,
  skip=5pt
}
\captionsetup[table]{
  format=hang,
  labelsep=quad,
  font={cumcmcap},
  labelfont={cumcmlab},
  position=top,
  skip=5pt
}
\captionsetup[subfigure]{
  font={cumcmsub},
  labelformat=parens,
  skip=3pt
}

% Table spacing & default 5-hao (10.5pt) table font matching CUMCM national-award exemplars
\renewcommand{\arraystretch}{1.16}
\AtBeginEnvironment{tabular}{\zihao{5}}
\AtBeginEnvironment{tabularx}{\zihao{5}}
\AtBeginEnvironment{longtable}{\zihao{5}}
\newcommand{\tabnote}[2][0.94\textwidth]{%
  \vspace{2pt}\par\noindent\centering\begin{minipage}{#1}\raggedright\zihao{-5}\songti #2\end{minipage}\par
}
\newcommand{\topbookrule}{\toprule[1.3pt]}
\newcommand{\midbookrule}{\midrule[0.6pt]}
\newcommand{\botbookrule}{\bottomrule[1.3pt]}

% List spacing
\setlist{
  topsep=0.25em,
  partopsep=0pt,
  itemsep=0.15em,
  parsep=0pt,
  leftmargin=2em
}

% Theorem / Lemma / Proposition / Proof environments (B & D problems)
\newtheoremstyle{cumcmthm}%
  {6pt}{6pt}{\songti}{2em}{\heiti\bfseries}{}{0.75em}{}
\theoremstyle{cumcmthm}
\newtheorem{theorem}{定理}
\newtheorem{lemma}{引理}
\newtheorem{proposition}{命题}
\newtheorem{corollary}{推论}
\newtheorem{definition}{定义}
\newtheorem{remark}{注}
\renewcommand{\proofname}{\hspace{2em}\heiti\bfseries 证明}
\renewcommand{\qedsymbol}{$\square$}

% Algorithm Chinese labels with proper quad separator
\floatname{algorithm}{算法}
\captionsetup[algorithm]{labelsep=quad,font={cumcmcap},labelfont={cumcmlab}}
\renewcommand{\algorithmicrequire}{\textbf{输入：}}
\renewcommand{\algorithmicensure}{\textbf{输出：}}

% Key equation subtle highlight box
\newcommand{\keyeq}[1]{\setlength{\fboxsep}{4pt}\fbox{$#1$}}

% Code listing style (used only if optional concise appendix included)
\lstset{
  frame=tb,
  framerule=0.8pt,
  rulecolor=\color{cumcmRuleGray},
  backgroundcolor=\color{cumcmLightBg},
  basicstyle=\zihao{-5}\ttfamily,
  keywordstyle=\color{cumcmNavy}\bfseries,
  commentstyle=\color{cumcmTeal},
  stringstyle=\color{cumcmCoral},
  showstringspaces=false,
  breaklines=true,
  columns=flexible,
  numbers=left,
  numberstyle=\tiny\color{cumcmSlate},
  xleftmargin=1.5em,
  aboveskip=6pt,
  belowskip=6pt
}

% Title & Standalone Page-1 Abstract + Keywords
\newcommand{\@cumcm@keywords}{}
\newcommand{\keywords}[1]{\renewcommand{\@cumcm@keywords}{#1}}

\renewcommand{\maketitle}{%
  \begin{center}
    \vspace*{-6mm}
    {\zihao{-2}\heiti\bfseries\linespread{1.25}\selectfont \@title \par}
    \vspace{5mm}
  \end{center}
}

\renewenvironment{abstract}{%
  \begin{center}
    {\zihao{4}\heiti\bfseries 摘\quad 要\par}
  \end{center}
  \vspace{2mm}
  \normalfont\zihao{-4}
  \setlength{\parindent}{2em}
  \par\indent\ignorespaces
}{%
  \par\vspace{4mm}
  \noindent{\zihao{-4}\heiti\bfseries 关键词：}{\normalfont\zihao{-4} \@cumcm@keywords\par}
  \clearpage
}

% Mandatory CUMCM AI Tool Usage Declaration
\newcommand{\aideclaration}[1]{%
  \section*{AI 工具使用声明}
  \addcontentsline{toc}{section}{AI 工具使用声明}
  #1\par
}

% GB/T 7714 References Styling (centered unnumbered heading, clean hanging indent)
\renewcommand{\refname}{参考文献}
\renewenvironment{thebibliography}[1]{%
  \section*{\refname}%
  \addcontentsline{toc}{section}{\refname}%
  \zihao{5}\songti
  \begin{list}{[\arabic{enumi}]}{%
    \usecounter{enumi}%
    \settowidth{\labelwidth}{[#1]}%
    \setlength{\leftmargin}{\labelwidth}%
    \addtolength{\leftmargin}{0.6em}%
    \setlength{\labelsep}{0.6em}%
    \setlength{\itemsep}{2.5pt}%
    \setlength{\parsep}{0pt}%
    \setlength{\topsep}{4pt}%
  }%
  \sloppy\clubpenalty4000\widowpenalty4000%
}{%
  \end{list}%
}

% Superscript citation helpers (compatible with official cumcmthesis.cls)
\providecommand{\upcite}[1]{\textsuperscript{\cite{#1}}}
\providecommand{\supercite}[1]{\textsuperscript{\cite{#1}}}

% Default ascending sort & range compression for multi-key citations ([10,5,11,12] -> [5,10–12]).
% Activates automatically when neither cite/natbib/gbt7714/biblatex is loaded, guaranteeing zero package clashes.
\ExplSyntaxOn
\seq_new:N \l__cumcm_cite_num_seq
\seq_new:N \l__cumcm_cite_other_seq
\seq_new:N \l__cumcm_cite_out_seq
\int_new:N \l__cumcm_run_start_int
\int_new:N \l__cumcm_run_end_int
\int_new:N \l__cumcm_run_len_int
\tl_new:N \l__cumcm_run_start_key_tl
\tl_new:N \l__cumcm_run_end_key_tl
\tl_new:N \g__cumcm_cur_val_tl

\cs_new:Npn \__cumcm_pair_num:nn #1#2 { #1 }
\cs_new:Npn \__cumcm_pair_key:nn #1#2 { #2 }

\cs_new_protected:Npn \__cumcm_cite_link:nn #1#2
  {
    \cs_if_exist:NTF \hyperlink
      { \hyperlink { cite.#1 } { #2 } }
      { #2 }
  }

\cs_new_protected:Npn \__cumcm_flush_cite_run:
  {
    \int_compare:nNnTF { \l__cumcm_run_len_int } = { 1 }
      {
        \seq_put_right:Nx \l__cumcm_cite_out_seq
          {
            \exp_not:N \__cumcm_cite_link:nn
              { \exp_not:V \l__cumcm_run_start_key_tl }
              { \int_use:N \l__cumcm_run_start_int }
          }
      }
      {
        \int_compare:nNnTF { \l__cumcm_run_len_int } = { 2 }
          {
            \seq_put_right:Nx \l__cumcm_cite_out_seq
              {
                \exp_not:N \__cumcm_cite_link:nn
                  { \exp_not:V \l__cumcm_run_start_key_tl }
                  { \int_use:N \l__cumcm_run_start_int }
              }
            \seq_put_right:Nx \l__cumcm_cite_out_seq
              {
                \exp_not:N \__cumcm_cite_link:nn
                  { \exp_not:V \l__cumcm_run_end_key_tl }
                  { \int_use:N \l__cumcm_run_end_int }
              }
          }
          {
            \seq_put_right:Nx \l__cumcm_cite_out_seq
              {
                \exp_not:N \__cumcm_cite_link:nn
                  { \exp_not:V \l__cumcm_run_start_key_tl }
                  { \int_use:N \l__cumcm_run_start_int }
                --
                \exp_not:N \__cumcm_cite_link:nn
                  { \exp_not:V \l__cumcm_run_end_key_tl }
                  { \int_use:N \l__cumcm_run_end_int }
              }
          }
      }
  }

\cs_new_protected:Npn \__cumcm_sorted_citex:nn #1#2
  {
    \if@filesw
      \immediate\write\@auxout{\string\citation{#2}}
    \fi
    \seq_clear:N \l__cumcm_cite_num_seq
    \seq_clear:N \l__cumcm_cite_other_seq
    \seq_clear:N \l__cumcm_cite_out_seq
    \clist_map_inline:nn { #2 }
      {
        \cs_if_exist:cTF { b@##1 }
          {
            \group_begin:
              \DeclareExpandableDocumentCommand \hyper@@link { O{} m m m } { ####4 }
              \tl_gset:Nx \g__cumcm_cur_val_tl { \use:c { b@##1 } }
            \group_end:
            \regex_match:nVTF { \A \d+ \Z } \g__cumcm_cur_val_tl
              {
                \seq_put_right:Nx \l__cumcm_cite_num_seq
                  { { \g__cumcm_cur_val_tl } { \tl_to_str:n { ##1 } } }
              }
              {
                \seq_put_right:Nx \l__cumcm_cite_other_seq
                  {
                    \exp_not:N \__cumcm_cite_link:nn
                      { \tl_to_str:n { ##1 } }
                      { \exp_not:V \g__cumcm_cur_val_tl }
                  }
              }
          }
          {
            \G@refundefinedtrue
            \@latex@warning
              { Citation~`##1'~on~page~\thepage \space undefined }
            \seq_put_right:Nn \l__cumcm_cite_other_seq { { \reset@font\bfseries ? } }
          }
      }
    \seq_sort:Nn \l__cumcm_cite_num_seq
      {
        \int_compare:nNnTF
          { \__cumcm_pair_num:nn ##1 } > { \__cumcm_pair_num:nn ##2 }
          { \sort_return_swapped: }
          { \sort_return_same: }
      }
    \int_zero:N \l__cumcm_run_len_int
    \seq_map_inline:Nn \l__cumcm_cite_num_seq
      {
        \int_compare:nNnTF { \l__cumcm_run_len_int } = { 0 }
          {
            \int_set:Nn \l__cumcm_run_start_int { \__cumcm_pair_num:nn ##1 }
            \int_set_eq:NN \l__cumcm_run_end_int \l__cumcm_run_start_int
            \tl_set:Nx \l__cumcm_run_start_key_tl { \__cumcm_pair_key:nn ##1 }
            \tl_set_eq:NN \l__cumcm_run_end_key_tl \l__cumcm_run_start_key_tl
            \int_set:Nn \l__cumcm_run_len_int { 1 }
          }
          {
            \int_compare:nNnTF { \__cumcm_pair_num:nn ##1 } = { \l__cumcm_run_end_int }
              { }
              {
                \int_compare:nNnTF { \__cumcm_pair_num:nn ##1 } = { \l__cumcm_run_end_int + 1 }
                  {
                    \int_incr:N \l__cumcm_run_end_int
                    \tl_set:Nx \l__cumcm_run_end_key_tl { \__cumcm_pair_key:nn ##1 }
                    \int_incr:N \l__cumcm_run_len_int
                  }
                  {
                    \__cumcm_flush_cite_run:
                    \int_set:Nn \l__cumcm_run_start_int { \__cumcm_pair_num:nn ##1 }
                    \int_set_eq:NN \l__cumcm_run_end_int \l__cumcm_run_start_int
                    \tl_set:Nx \l__cumcm_run_start_key_tl { \__cumcm_pair_key:nn ##1 }
                    \tl_set_eq:NN \l__cumcm_run_end_key_tl \l__cumcm_run_start_key_tl
                    \int_set:Nn \l__cumcm_run_len_int { 1 }
                  }
              }
          }
      }
    \int_compare:nNnT { \l__cumcm_run_len_int } > { 0 }
      { \__cumcm_flush_cite_run: }
    \seq_concat:NNN \l__cumcm_cite_out_seq \l__cumcm_cite_out_seq \l__cumcm_cite_other_seq
    [\seq_use:Nn \l__cumcm_cite_out_seq { , }
    \tl_if_blank:nF { #1 } { ,~#1 } ]
  }

\AtBeginDocument
  {
    \@ifpackageloaded { cite } { }
      {
        \@ifpackageloaded { natbib } { }
          {
            \@ifpackageloaded { gbt7714 } { }
              {
                \@ifpackageloaded { biblatex } { }
                  {
                    \RenewDocumentCommand \cite { o m }
                      {
                        \IfNoValueTF { #1 }
                          { \__cumcm_sorted_citex:nn { } { #2 } }
                          { \__cumcm_sorted_citex:nn { #1 } { #2 } }
                      }
                  }
              }
          }
      }
  }
\ExplSyntaxOff

\endinput
