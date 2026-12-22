"""Shared inputs for the final-data rebuild of the Google Doc "An OCEAN of AI-Native Psychometrics (c) peers".
Every figure and the page text read trait names, order and % from here, so they cannot drift apart.
  names: 4_names_and_1961_flow/names.py (the ONE place the names live)
  order and %: run main-20261208T203627Z s2_all/variance.tsv (all36, k = 4, main), biggest first."""
import csv, os, sys

RUN = "WORKDIR/village-then-1208/runs/main-20261208T203627Z"
FLOWS = "WORKDIR/village-flows-1208-ct"
OLD = "WORKDIR/village-doc-page-1207/round10-peers/allfresh"
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, FLOWS)
from names import TRAIT_NAME, IPIP_SHOW  # noqa: E402

K = 4
_var = {r["factor"]: float(r["share_of_item_variance"]) for r in csv.DictReader(open(os.path.join(RUN, "s2_all", "variance.tsv")), delimiter="\t")
        if r["item_set"] == "all36" and r["k"] == "4" and r["method"] == "main"}
FKEYS = sorted(_var, key=lambda f: -_var[f])            # F1..F4 by % variance, biggest first
assert FKEYS == ["F1", "F2", "F3", "F4"], FKEYS
NAMES = [TRAIT_NAME[f] for f in FKEYS]
VAR = {TRAIT_NAME[f]: _var[f] for f in FKEYS}
PCT = {n: "%.0f%%" % (100 * v) for n, v in VAR.items()}
# 1961 construct colors, fixed in every view (fig_flow_k.py SPECTRUM by its FIXED left order). IPIP factors take
# their 1961 partner's color (Conscientiousness = Dependability, Openness = Culture, Extraversion = Surgency).
C1961 = {"Emotional Stability": "#5899DA", "Dependability": "#50A565", "Culture": "#F4CA25",
         "Agreeableness": "#E77123", "Surgency": "#B32E19"}
ORDER1961 = list(C1961)
PARTNER = {"Emotional Stability": "Emotional Stability", "Conscientiousness": "Dependability",
           "Intellect/Imagination": "Culture", "Agreeableness": "Agreeableness", "Extraversion": "Surgency"}
ORDERIPIP = list(PARTNER)
CIPIP = {k: C1961[v] for k, v in PARTNER.items()}
