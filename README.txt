===============================================================================
QUESTIONNAIRE ANALYSIS & PERSONALIZED FEEDBACK EMAILS
Owner personality (NEO-FFI) and dog behavior (C-BARQ)
===============================================================================

WHAT THIS PROJECT DOES
-------------------------------------------------------------------------------
The study collected one questionnaire response per owner/dog pair. Each row of
the data file is one respondent; each column is one attribute. The project does
two things with that data:

  1. Scores the questionnaire and produces descriptive statistics
     (scripts/analyze_questionnaire.py)

  2. Compiles a personalized feedback email for every respondent, with charts
     and statements tailored to that person's own results
     (scripts/compose_emails.py)


THE DATA
-------------------------------------------------------------------------------
The raw export contains four kinds of columns:

  NEO1 .. NEO60        Owner personality items (NEO-FFI), Likert 1-5.
  CB1-1 .. CB7-13      Dog behavior items (C-BARQ), 0-4.
  O.* and D.*          Coded owner and dog demographics (O.age, O.sex, O.edu,
                       D.breed, D.age, D.sex, D.neut, D.ownership,
                       D.trainability, D.chronicpain).
  Farsi text columns   Human-readable duplicates of the coded columns, as
                       exported by the survey platform. These mirror the numeric
                       codes and are NOT analyzed; they are used only to decode
                       demographic codes into readable labels for the frequency
                       tables.

Also present and excluded from all analysis: respondent name (PII), response
IDs, timestamps, and the optional email/phone free-text fields.

IMPORTANT: the data file contains personal information. It is gitignored and
must never be committed. Keep it locally, e.g. at data/questionnaire.xlsx.


HOW THE SCORES ARE COMPUTED
-------------------------------------------------------------------------------
Individual NEO and CB items are not interpreted on their own. They are first
combined into composite scores.

Big Five personality domains
  Each of the 60 NEO items belongs to a domain determined by (item number mod 5):

      i mod 5 == 1   ->  Neuroticism        (NEO1,  NEO6,  NEO11, ...)
      i mod 5 == 2   ->  Extraversion       (NEO2,  NEO7,  NEO12, ...)
      i mod 5 == 3   ->  Openness           (NEO3,  NEO8,  NEO13, ...)
      i mod 5 == 4   ->  Agreeableness      (NEO4,  NEO9,  NEO14, ...)
      i mod 5 == 0   ->  Conscientiousness  (NEO5,  NEO10, NEO15, ...)

  Each domain is the SUM of its 12 items, so a raw domain score runs 12 to 60.

T-scores
  Raw domain scores are standardized:  T = 50 + 10 * (raw - mean) / sd

  By default the mean and sd come from THIS SAMPLE, so a T-score says where a
  respondent sits relative to the other people in the study, not relative to the
  general population. To standardize against published NEO-FFI norms instead,
  supply a norms file and pass --norms (see below). If the feedback emails need
  to make population-referenced claims, use published norms.

C-BARQ traits
  Each of the 14 traits is the MEAN of a fixed set of items (range 0-4):

      Excitability                      CB1-1, CB1-2
      Stranger-directed aggression      CB2-1, CB2-4, CB2-7
      Owner-directed aggression         CB2-2, CB2-3, CB2-5
      Dog-directed aggression           CB2-6, CB2-8
      Familiar dog aggression           CB2-9, CB2-10
      Stranger-directed fear            CB3-1, CB3-3
      Nonsocial fear                    CB3-2, CB3-4, CB3-6
      Dog-directed fear                 CB3-5, CB3-7
      Touch sensitivity                 CB3-8, CB3-9
      Separation-related behavior       CB4-1, CB4-2, CB4-3
      Attachment and attention-seeking  CB5-1, CB5-2
      Training difficulty               CB6-1, CB6-2, CB6-3
      Chasing                           CB7-1, CB7-2
      Energy level                      CB7-10, CB7-11

Missing data
  A composite is left empty (NaN) if ANY of its required items is missing for
  that respondent, rather than averaging over the items that happen to be
  present. This is why some C-BARQ traits report a smaller n than others
  (Familiar dog aggression in particular).


SETUP
-------------------------------------------------------------------------------
  python3 -m venv .venv
  source .venv/bin/activate
  pip install -r requirements.txt

Requires Python 3.8+. Dependencies: pandas, openpyxl, pyyaml, matplotlib.


STEP 1 - STATISTICAL ANALYSIS
-------------------------------------------------------------------------------
  python scripts/analyze_questionnaire.py data/questionnaire.xlsx \
      --output data/questionnaire_report.xlsx

Writes an Excel workbook with four sheets:

  Per_Respondent_Scores   One row per respondent: 5 raw Big Five domain scores
                          and 14 C-BARQ trait scores.
  BigFive_T_Scores        The same five domains converted to T-scores.
  Trait_Stats             Descriptive statistics for all 19 composites: n,
                          missing, mean, sd, min, quartiles, median, max, skew,
                          kurtosis.
  Demographics_Freq       Frequency and percentage for each coded demographic,
                          with the code decoded to its original Farsi label.

It also prints the Big Five and C-BARQ summary tables to the console.


STEP 2 - WRITE THE STATEMENTS
-------------------------------------------------------------------------------
Edit config/statements.yaml. This is the only file you need to change to control
what the emails say; the scripts never invent text.

  Big Five - five bands per domain, selected by the respondent's T-score,
  rounded to the nearest integer:

      very_low     0 - 34
      low         35 - 44
      moderate    45 - 55
      high        56 - 65
      very_high   66 and above

  Write one statement for each of the 5 domains x 5 bands. Leave any band as ""
  to skip that paragraph for respondents who fall in it.

  C-BARQ - NOT banded. A trait's statement is included only when that dog's
  score is at or above a threshold, so a dog with two traits over threshold gets
  exactly two paragraphs and a dog with none gets none. Set the threshold with
  the cbarq_threshold key (default 2.0). Override it for a single trait by
  writing that entry as a mapping instead of a string:

      Excitability:
        threshold: 3.0
        text: "..."

  cbarq_intro is an optional lead-in paragraph, included only when at least one
  trait is flagged.

  greeting, closing, and subject are also configurable. {name} may be used in
  any statement and is replaced with the owner's name (falls back to
  "Dog Owner" when the name field is blank).

  LINKS. Any statement may contain a markdown-style link:

      [لینک پرسشنامه]({url})       or   [text](https://example.com)

  It becomes a real hyperlink in the HTML part of the email and reads as
  "text (https://...)" in the plain-text part. {url} is filled from the
  questionnaire_url key at the top of config/statements.yaml, or from --url on
  the command line, so the share link lives in exactly one place. Paste the
  PUBLIC questionnaire link there -- never a per-respondent review link from
  the data export, which would expose that person's own answers. The script
  warns before writing if {url} is used and questionnaire_url is not a real
  link.

Choosing the C-BARQ threshold matters -- it decides how much each owner reads.
Across the 56 respondents in the current data set:

      threshold   mean statements/dog   dogs with none   max
        1.5              8.0                   0          14
        2.0              6.4                   0          13
        2.5              4.2                   3           8
        3.0              3.1                   4           7
        3.5              1.6                  13           4


STEP 3 - COMPILE THE EMAILS
-------------------------------------------------------------------------------
  python scripts/compose_emails.py data/questionnaire.xlsx

Options:
  --statements PATH        Statement bank (default config/statements.yaml)
  --labels PATH            Chart display labels (default config/labels.yaml)
  --url URL                Public questionnaire link, usable as {url} in statements
  --direction auto|rtl|ltr Email text direction (default auto)
  --norms PATH             YAML of published norms, {Domain: {mean: m, sd: s}};
                           without it, T-scores are standardized to this sample
  --cbarq-threshold N      Override the global threshold from the config
  --output-dir DIR         Default output/emails
  --summary PATH           Default output/emails_summary.xlsx

Produces, per respondent (named by anonymous response ID):

  <id>.eml                 Ready-to-send email: plain-text and HTML versions,
                           with both charts embedded inline
  <id>.html                Standalone HTML preview to open in a browser
  charts/<id>_bigfive.png  Radar chart of the five Big Five T-scores, with the
                           average range (T 45-55) shaded for reference
  charts/<id>_cbarq.png    Horizontal bar chart of all 14 C-BARQ traits, sorted
                           high to low, with a threshold line; bars at or above
                           threshold are shown in red and marked with a triangle

Plus one summary workbook (output/emails_summary.xlsx) listing every
respondent's raw scores, T-scores, bands, which traits were flagged, and the
full email text -- review this before sending anything.

The emails are generated as files only. Nothing is sent; delivery is a separate,
manual step.


PROJECT LAYOUT
-------------------------------------------------------------------------------
  README.txt                        This file
  requirements.txt                  Python dependencies
  config/statements.yaml            The statement bank you author
  scripts/analyze_questionnaire.py  Scoring + descriptive statistics
  scripts/compose_emails.py         Per-respondent email compilation
  scripts/charts.py                 Radar and bar chart rendering
  data/                             Raw data (gitignored - contains PII)
  output/                           Generated emails and charts (gitignored)


NOTES AND LIMITATIONS
-------------------------------------------------------------------------------
- Sample-relative T-scores. Unless --norms is supplied, "very high" means high
  relative to these respondents, not relative to the general population. Word
  the statements accordingly.

- No reverse-keying. Domain scores are plain sums of the items as they appear in
  the data. If the source data has not already been reverse-coded where the
  NEO-FFI requires it, that must be handled before running this analysis.

- Persian / right-to-left output is supported end to end:

    * Email text direction is decided automatically. If the statements contain
      Persian or Arabic characters, the HTML is emitted with dir="rtl",
      right-aligned paragraphs, an Arabic-capable font stack and a taller line
      height, and each paragraph of the plain-text alternative is prefixed with
      a right-to-left mark. Force it either way with --direction rtl|ltr.

    * Chart labels come from config/labels.yaml, which ships with Persian names
      for all five domains, all fourteen C-BARQ traits, and every chart title,
      axis label and legend entry. Only the values are translated -- the keys on
      the left must keep their English names, since the scripts compute against
      them. Delete or rename the file to fall back to English labels.

    * Persian chart text is passed to matplotlib as-is. Matplotlib does its own
      cursive shaping and bidirectional reordering (verified against the
      browser's rendering on matplotlib 3.8, 3.10 and 3.11), so the text must
      NOT be pre-processed with arabic_reshaper / python-bidi -- doing so
      applies those steps twice and the labels come out reversed and scrambled.
      All that is required is a font with Arabic-script glyphs:
          apt-get install -y fonts-noto-core
      Glyphs come from Noto Sans Arabic with DejaVu Sans behind it for Latin
      and symbols. Without an Arabic-capable font, Persian labels render as
      blank boxes.

    * When the labels are Persian the C-BARQ bar chart mirrors itself: bars grow
      right to left from the right edge, trait names sit on the right, and the
      title, legend and footnote flip accordingly, so the chart reads in the
      same direction as the text. The radar chart needs no mirroring.

    * persian_digits: true in config/labels.yaml renders numbers as ۰۱۲۳۴ with
      the Persian decimal separator. Set it to false for Latin digits.

- Privacy. Data and output directories are gitignored. Output files are named by
  anonymous response ID rather than by name, but the email bodies themselves
  contain personal results; handle and store them accordingly.
