"""Intake drafter: free-text facts -> structured Form 37A draft (sections B-F), plus the questions still open.

Deterministic, rule-based extraction (no model call), so it is testable and free. Everything it fills is a
draft for the user to check; amounts are converted to euro per week for Section B.
Never invents a value: a field with no evidence stays empty and becomes a question.
"""
import re
from . import form37a as F

PER = [(r"(?:a|per|each|every|/)\s?(?:week|wk)\b|\bweekly\b", 1.0),
       (r"(?:a|per|each|every|/)\s?(?:fortnight)\b|\bfortnightly\b|every (?:two|2) weeks", 0.5),
       (r"(?:a|per|each|every|/)\s?(?:month|mth)\b|\bmonthly\b", 12 / 52),
       (r"(?:a|per|each|every|/)\s?(?:year|yr)\b|\bannual(?:ly)?\b|\bp\.?a\.?\b", 1 / 52)]
AMT = re.compile(r"(?:€|eur(?:o)?s?\s?)\s?(\d[\d ]*(?:\.\d+)?)\s?([kK])?\b|\b(\d[\d ]*(?:\.\d+)?)\s?([kK])?\s?(?:euro|eur)\b")

INCOME_RULES = [
    ("working_family_payment", r"working family|\bwfp\b|family income supplement|\bfis\b"),
    ("social_welfare", r"jobseeker|social welfare|disability allowance|carer'?s allowance|child benefit|illness benefit|one.parent|state pension|widow|invalidity|supplementary welfare|rent supplement|hap\b"),
    ("maintenance_received", r"(?:receive|receives|received|get|gets|getting)\b[^.]{0,40}maintenance|maintenance[^.]{0,25}\b(?:received|from (?:him|her|my|the))|maintenance (?:to|paid to) me"),
    ("pension_income", r"(?:draw|draws|drawing|receive|receives|receiving|get|gets)\b[^.]{0,25}pension|pension (?:income|payment)|retirement pension"),
    ("other_income", r"rental income|rent from|rents out|lodger|dividend|interest income|side income|casual work"),
    ("net_earnings", r"\bearn|salary|wage|take.?home|net (?:pay|income|earnings)|gross|paid €|income from (?:work|employment)|\bnet\b|\bincome\b|\b(?:make|makes|clear|clears)\b|bring(?:s)? home"),
]
EXPENSE_RULES = [
    ("mortgage_protection", r"mortgage protection"),
    ("property_charges_tax", r"property tax|\blpt\b|management (?:fee|charge)|service charge"),
    ("home_insurance", r"home insurance|house insurance|buildings insurance"),
    ("vehicle_loan", r"car (?:loan|finance|repayment)|vehicle (?:loan|finance)|hire purchase"),
    ("vehicle_insurance", r"car insurance|motor insurance|vehicle insurance"),
    ("vehicle_tax", r"motor tax|vehicle tax|car tax"),
    ("rent_mortgage", r"mortgage|\brent\b"),
    ("repairs_maintenance", r"repairs?\b|upkeep"),
    ("electricity", r"electric"),
    ("heating", r"heating|\boil\b|\bgas\b|solid fuel|\bcoal\b|\bturf\b"),
    ("telephone_utilities", r"phone|broadband|internet|mobile|water charge|bin (?:charge|collection)|utilities"),
    ("tv_streaming", r"\btv\b|television|netflix|streaming|licence"),
    ("child_maintenance", r"child maintenance"),
    ("maintenance_paid", r"maintenance"),
    ("childcare", r"childcare|creche|crèche|childminder|after.?school"),
    ("education", r"school|education|college|tuition|grinds|university|fees"),
    ("pension_contributions", r"pension contribution|contribute[^.]{0,15}pension"),
    ("life_other_insurance", r"life (?:assurance|insurance)|health insurance|\bvhi\b|laya|irish life|insurance"),
    ("memberships", r"membership|gym|subscription"),
    ("personal_loans", r"loan|credit card repayment|credit union"),
    ("dental", r"dent|orthodont"),
    ("counselling", r"counsell|therap"),
    ("medical", r"medical|doctor|\bgp\b|prescription|medication|physio|hospital"),
    ("fuel", r"fuel|petrol|diesel"),
    ("public_transport", r"\bbus\b|\btrain\b|leap card|public transport|luas|dart|commut"),
    ("clothing_footwear", r"cloth|footwear|shoes"),
    ("food_housekeeping", r"food|grocer|housekeeping|shopping|household"),
]
CHILD_RX = re.compile(r"\b(child|children|kids?|son|daughter|boys?|girls?)\b|\bchild's", re.I)
CHILD_VARIANT = {"clothing_footwear": "child_clothing", "medical": "child_medical", "dental": "child_dental", "counselling": "child_counselling"}
ASSET_RX = re.compile(r"worth|valued|value of|valuation|market value|savings|in (?:the )?(?:bank|credit union|account)|deposit|balance of|equity", re.I)
DEBT_RX = re.compile(r"\bowe[sd]?\b|outstanding|owing|overdraft|arrears|credit card|debt|loan of|loan balance|mortgage balance|balance (?:on|of) the mortgage|borrowed", re.I)
ASSET_KINDS = [("Family home / property", r"house|home|property|apartment|flat|bungalow|site\b|land|farm|holiday home|rental"),
               ("Savings / bank", r"saving|bank|credit union|deposit|account|cash"),
               ("Vehicle", r"\bcar\b|\bvan\b|vehicle|motorbike"),
               ("Investments", r"shares?|investment|bonds?|stocks?|crypto"),
               ("Business", r"business|company|shop|practice|partnership")]
PENSION_RX = re.compile(r"pension|prsa|\bavc\b|superannuation|retirement (?:fund|plan)", re.I)
DB_RX = re.compile(r"defined.benefit|final salary|public sector|civil serv|teacher|garda|nurse|\bhse\b|army|defence forces|superannuation|\bdb\b", re.I)
DC_RX = re.compile(r"defined.contribution|prsa|personal pension|\bavc\b|\bdc\b|retirement (?:fund|plan)", re.I)
SERVICE_RX = re.compile(r"(\d{1,2})\s*years?(?:'s)?(?: of)?\s*(?:reckonable |pensionable |full )?(?:service|contributions|in the scheme|reckonable)|(?:joined|since|from) (?:the scheme )?(?:in )?(\d{4})", re.I)
NPA_RX = re.compile(r"(?:normal )?pensionable age(?: of| is| at)?\s*(\d\d)|retire(?:s|ment)?(?: age)?(?: at| of)\s*(\d\d)|(?:at|age) (\d\d) (?:normal|retire)", re.I)
NAME_RX = re.compile(r"((?:[A-Z][\w&'-]*\s){1,4}?(?:Pension|Superannuation|Retirement)(?:\s(?:Scheme|Fund|Plan|Trust))?)")


def to_weekly(amount, clause):
    for rx, f in PER:
        if re.search(rx, clause, re.I):
            return round(amount * f, 2), True
    return amount, False


def amounts(clause):
    out = []
    for m in AMT.finditer(clause):
        num = (m.group(1) or m.group(3) or "").replace(" ", "")
        k = m.group(2) or m.group(4)
        if not num:
            continue
        v = float(num) * (1000 if k else 1)
        out.append((v, m.start(), m.end()))
    return out


SPOUSE_SUBJ = re.compile(r"^\W*(?:and )?(?:(?:my|our) )?(?:wife|husband|spouse|partner|ex)\b|^\W*(?:he|she)\b|\b(?:his|her) (?:salary|income|wages|pay|pension)", re.I)


def segment(cl, ams, j):
    """The words around amount j: from the previous ',' / ' and ' / amount to the next one."""
    s_, e_ = ams[j][1], ams[j][2]
    lo = ams[j - 1][2] if j else 0
    pre = cl[lo:s_]
    cut = max(pre.rfind(" and "), pre.rfind(","))
    lo = lo + (cut + 1 if cut >= 0 else 0)
    hi = ams[j + 1][1] if j + 1 < len(ams) else len(cl)
    post = cl[e_:hi]
    cuts = [x for x in (post.find(" and "), post.find(",")) if x >= 0]
    hi = e_ + min(cuts) if cuts else hi
    return cl[lo:hi]


def clauses(text):
    t = re.sub(r"(?<=\d),(?=\d{3})", "", text)
    t = re.sub(r"(?<=\d)\.(?=\d{3}\b)", "", t)
    parts = re.split(r"(?<=[a-z0-9\)])[.;]\s+|\n+|,\s+(?=(?:and |but )?(?:I|we|he|she|they|the|my|our|his|her)\b)|\bbut\b|\band (?=(?:I|we|he|she|they|my|our|his|her|the)\b)", t)
    return [p.strip() for p in parts if p and p.strip()]


def draft_intake(text, speaker="user"):
    """Return dict(fields, missing, warnings, completeness)."""
    income, expenses, assets, debts, warnings = {}, {}, [], [], []
    pensions, state = [], {"dependents": None, "completed_by": None, "pensions_answered": False, "assets_none": False,
                           "debts_none": False}
    low_all = text.lower()
    if re.search(r"\b(i am|i'm|i’m|am) (?:the )?applicant\b|\bapplicant here\b|\bi (?:issued|started|brought|began|filed)\b[^.]{0,30}(?:proceedings|divorce|application)|\bmy (?:wife|husband|spouse) is the respondent", text, re.I):
        state["completed_by"] = "Applicant"
    elif re.search(r"\b(i am|i'm|i’m|am) (?:the )?respondent\b|\brespondent here\b|\b(?:my (?:wife|husband|spouse)|he|she) (?:issued|started|brought|began|filed)\b[^.]{0,30}(?:proceedings|divorce|application)|i (?:was|have been) served|i am being sued", text, re.I):
        state["completed_by"] = "Respondent"
    if re.search(r"\bno (?:dependent|children|kids)\b|children (?:are|is) (?:all )?(?:adults?|grown|independent)|adult children|no dependants?", text, re.I) and not re.search(r"\bdependent child|\bat school", text, re.I):
        state["dependents"] = False
    elif CHILD_RX.search(text) and re.search(r"\b(?:aged?|age) (?:\d|1[0-7])\b|\b(?:[0-9]|1[0-7])[- ]year[- ]old|dependent|at school|primary school|secondary school|creche|crèche|childcare|toddler|baby|teenager|\b(?:son|daughter|child|boy|girl),? (?:aged )?(?:[0-9]|1[0-7])\b|\b(?:[0-9]|1[0-7]) and (?:[0-9]|1[0-7])\b", text, re.I):
        state["dependents"] = True
    if re.search(r"\bno pension\b|don'?t have a pension|do not have a pension|have no pension|no pension (?:provision|scheme)", text, re.I):
        state["pensions_answered"] = True
    if re.search(r"\bno (?:debts?|liabilities|loans)\b|debt.free|no other debts", text, re.I):
        state["debts_none"] = True
    if re.search(r"\bno assets\b|own nothing|nothing in my name", text, re.I):
        state["assets_none"] = True

    cur_pension = None
    for cl in clauses(text):
        low = cl.lower()
        ams = amounts(cl)
        # ---- pensions (descriptive clauses, not income/contribution amounts)
        if cur_pension is not None and not PENSION_RX.search(cl) and re.search(r"service|pensionable|retire", cl, re.I) and not SPOUSE_SUBJ.search(cl):
            m = SERVICE_RX.search(cl)
            if m and not cur_pension.get("reckonable_service"): cur_pension["reckonable_service"] = (f"{m.group(1)} years" if m.group(1) else f"from {m.group(2)}")
            m = NPA_RX.search(cl)
            if m and not cur_pension.get("normal_pensionable_age"): cur_pension["normal_pensionable_age"] = next(g for g in m.groups() if g)
        if PENSION_RX.search(cl) and not SPOUSE_SUBJ.search(cl) and not re.search(r"contribut\w+[^.]{0,30}(?:€|\d+ ?%)|pension (?:income|payment)|(?:draw|receiv|get)\w*[^.]{0,20}pension", cl, re.I):
            ty = "Defined contribution / PRSA" if DC_RX.search(cl) and not re.search(r"defined.benefit|final salary", cl, re.I) else ("Defined benefit" if DB_RX.search(cl) else None)
            nm = NAME_RX.search(cl)
            name = re.sub(r"^(?:The|My|His|Her|A|An|And)\s+", "", nm.group(1).strip()) if nm else None
            if not name:
                nm2 = re.search(r"(?i:pension|prsa|avc)(?: fund| plan| scheme)?,? (?:with|from|through|at|by)\s+((?:[A-Z][\w&'-]*)(?:\s[A-Z][\w&'-]*){0,2})", cl)
                name = nm2.group(1) if nm2 else None
            if name and re.fullmatch(r"(?:occupational|company|private|state|public|personal)?\s*Pension", name, re.I):
                name = None
            new = cur_pension is None or (name and cur_pension.get("name") and name != cur_pension["name"]) or \
                (re.search(r"\b(?:another|second|also has|also have|separate)\b", cl, re.I) and ty and ty != cur_pension.get("type"))
            if new:
                cur_pension = {}
                pensions.append(cur_pension)
            if name: cur_pension["name"] = name
            if ty and not cur_pension.get("type"): cur_pension["type"] = ty
            m = SERVICE_RX.search(cl)
            if m: cur_pension["reckonable_service"] = (f"{m.group(1)} years" if m.group(1) else f"from {m.group(2)}")
            m = NPA_RX.search(cl)
            if m: cur_pension["normal_pensionable_age"] = next(g for g in m.groups() if g)
        if not ams:
            continue
        for j, (v, s_, e_) in enumerate(ams):
            seg = segment(cl, ams, j)
            child = bool(CHILD_RX.search(seg))
            w, had_period = to_weekly(v, seg)
            if not had_period:
                is_debt = (DEBT_RX.search(seg) and not re.search(r"savings|worth|valued", seg, re.I)) or re.search(r"mortgage balance|owe[sd]? [^.]{0,30}mortgage|outstanding mortgage|balance (?:on|of) the mortgage", seg, re.I)
                if is_debt:
                    desc = "Mortgage" if re.search(r"mortgage", seg, re.I) else "Credit card" if re.search(r"credit card", seg, re.I) else "Loan" if re.search(r"loan|borrow", seg, re.I) else "Other debt"
                    debts.append({"description": desc, "amount": v})
                elif ASSET_RX.search(seg):
                    desc = next((d for d, rx in ASSET_KINDS if re.search(rx, seg, re.I)), "Other asset")
                    assets.append({"description": desc, "value": v})
                continue
            if SPOUSE_SUBJ.search(seg) and not re.search(r"maintenance", seg, re.I):
                continue                  # the affidavit is about the deponent's own means
            is_income = next((fid for fid, rx in INCOME_RULES if re.search(rx, seg, re.I)), None)
            is_exp = next((fid for fid, rx in EXPENSE_RULES if re.search(rx, seg, re.I)), None)
            if is_income == "net_earnings" and is_exp and not re.search(r"\bearn|salary|wage|take.?home|net (?:pay|income)", seg, re.I):
                is_income = None
            if is_income:
                income[is_income] = round(income.get(is_income, 0) + w, 2)
                if re.search(r"\bgross\b", seg, re.I) and not re.search(r"\bnet\b|take.?home", seg, re.I):
                    warnings.append("An income figure looks gross; the form asks for net earnings after tax and deductions. Please confirm the net amount.")
            elif is_exp:
                if child and is_exp in CHILD_VARIANT:
                    is_exp = CHILD_VARIANT[is_exp]
                expenses[is_exp] = round(expenses.get(is_exp, 0) + w, 2)
    # pensions with partial data: keep only entries that have something
    pensions = [p for p in pensions if p]
    if pensions:
        state["pensions_answered"] = True
    fields = {"completed_by": state["completed_by"], "income": income or None, "expenses": expenses or None,
              "assets": assets or ([] if state["assets_none"] else None), "pensions": pensions if pensions else ([] if state["pensions_answered"] else None),
              "debts": debts or ([] if state["debts_none"] else None), "dependents": state["dependents"]}
    if income: fields["total_weekly_income"] = round(sum(income.values()), 2)
    if expenses: fields["total_weekly_expenses"] = round(sum(expenses.values()), 2)
    if assets: fields["total_assets"] = round(sum(a["value"] for a in assets), 2)
    if debts: fields["total_debts"] = round(sum(d["amount"] for d in debts), 2)
    missing = []
    for fid, sec, q in F.REQUIRED:
        v = fields.get(fid)
        if v is None:
            missing.append(dict(field=fid, section=sec, question=q))
    for i, p in enumerate(fields["pensions"] or [], 1):
        for k, label in F.PENSION_FIELDS.items():
            if not p.get(k):
                missing.append(dict(field=f"pensions[{i}].{k}", section="D", question=f"Pension {i}: what is the {label.lower()}?"))
    if fields["dependents"] is True:
        missing.append(dict(field="dependents.details", section="F", question="For each dependent: name, date of birth, and any income, expenses, assets or debts."))
    n_req = len(F.REQUIRED) + sum(len(F.PENSION_FIELDS) for _ in (fields["pensions"] or []))
    filled = n_req - len(missing) + (1 if fields["dependents"] is True else 0)
    return dict(source=F.SOURCE, fields=fields, missing=missing, warnings=sorted(set(warnings)),
                completeness=round(max(0, filled) / n_req, 3), not_drafted=F.NOT_DRAFTED)
