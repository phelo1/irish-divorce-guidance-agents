"""Writes evals/data/intake_cases.jsonl: 14 synthetic narratives (invented people, not from any judgment) with gold fields.
Gold amounts are euro per week (Section B) or euro totals (C, E). gold_missing = required fields the narrative does NOT give."""
import json, os
C = []
def case(id, text, **gold): C.append(dict(id=id, text=text, gold=gold))

case("I01", "I am the applicant. I take home about €2,600 a month. We pay €1,200 a month on the mortgage and I spend roughly €75 a week on groceries. Our house is worth €380,000 and we still owe €210,000 on it. I have €15,000 in the credit union. No pension of my own. We have one son, aged 8, at primary school. No other debts.",
     completed_by="Applicant", income={"net_earnings": 600.0}, expenses={"rent_mortgage": 276.92, "food_housekeeping": 75.0},
     assets=[380000, 15000], debts=[210000], pensions=[], dependents=True, missing=["dependents.details"])
case("I02", "I'm the respondent. My salary is €52,000 a year before tax but I take home €3,300 a month. Rent on my flat is €1,150 a month. Electricity about €40 a month and heating oil €60 a month. I own a car worth €6,500. I have a defined benefit pension with the HSE Superannuation Scheme, 18 years of service, retire at 66. I owe €3,000 on a credit card.",
     completed_by="Respondent", income={"net_earnings": 761.54}, expenses={"rent_mortgage": 265.38, "electricity": 9.23, "heating": 13.85},
     assets=[6500], debts=[3000], pensions=[{"name": "HSE Superannuation Scheme", "type": "Defined benefit", "reckonable_service": "18 years", "normal_pensionable_age": "66"}],
     dependents=None, missing=["dependents"])
case("I03", "I issued the divorce proceedings. I get €350 a week in net wages plus Child Benefit of €140 a month. My husband pays me maintenance, I receive €200 a fortnight. I pay €90 a week for the creche. We have two children aged 3 and 5. I have nothing in savings and my only asset is a 2018 car, worth around €9,000. I have a PRSA with Irish Life but I don't know the details.",
     completed_by="Applicant", income={"net_earnings": 350.0, "social_welfare": 32.31, "maintenance_received": 100.0}, expenses={"childcare": 90.0},
     assets=[9000], debts=None, pensions=[{"name": "Irish Life", "type": "Defined contribution / PRSA", "reckonable_service": None, "normal_pensionable_age": None}],
     dependents=True, missing=["debts", "pensions[1].reckonable_service", "pensions[1].normal_pensionable_age", "dependents.details"])
case("I04", "We are both retired. I am the respondent. I draw a pension of €1,400 a month from the ESB Pension Scheme and the State Pension of €277 a week. Our children are all adults and independent. We own the family home, valued at €450,000, with no mortgage. I have €60,000 in savings and €25,000 in shares. I pay €55 a week for health insurance and €300 a month on food.",
     completed_by="Respondent", income={"pension_income": 323.08, "social_welfare": 277.0}, expenses={"life_other_insurance": 55.0, "food_housekeeping": 69.23},
     assets=[450000, 60000, 25000], debts=None, pensions=None, dependents=False, missing=["debts", "pensions"])
case("I05", "I run a small shop. After tax I make about €48,000 a year. My business is worth about €120,000. My wife earns €2,000 a month and pays the mortgage of €900 a month. I pay €500 a month in child maintenance. I rent a flat for €950 a month. I owe €20,000 on a business loan and I have no pension.",
     income={"net_earnings": 923.08}, expenses={"child_maintenance": 115.38, "rent_mortgage": 219.23},
     assets=[120000], debts=[20000], pensions=[], dependents=None, completed_by=None, missing=["completed_by", "dependents"])
case("I06", "I am the applicant. I work part time, earning €1,100 a month. I get the Working Family Payment of €95 a week. Our rent is €800 a month after HAP. I pay €30 a week on electricity and €25 a week for the bus. Three children, aged 7, 10 and 14, all at school. School costs about €50 a month and the dentist €40 a month for the children. I have no assets and no debts and no pension.",
     completed_by="Applicant", income={"net_earnings": 253.85, "working_family_payment": 95.0}, expenses={"rent_mortgage": 184.62, "electricity": 30.0, "public_transport": 25.0, "education": 11.54, "child_dental": 9.23},
     assets=[], debts=[], pensions=[], dependents=True, missing=["dependents.details"])
case("I07", "I am the respondent in the divorce. My husband and I have been separated for four years. I'm a teacher and my net pay is €3,900 a month. I am in the Teachers Superannuation Scheme, I have about 24 years of service and my normal pensionable age is 65. I also have an AVC fund. My mortgage payment is €1,650 a month. The house is valued at €520,000 and the balance outstanding is €240,000. I have €22,000 in bank accounts. No children under 18.",
     completed_by="Respondent", income={"net_earnings": 900.0}, expenses={"rent_mortgage": 380.77},
     assets=[520000, 22000], debts=[240000], pensions=[{"name": "Teachers Superannuation Scheme", "type": "Defined benefit", "reckonable_service": "24 years", "normal_pensionable_age": "65"},
                                                          {"name": None, "type": "Defined contribution / PRSA", "reckonable_service": None, "normal_pensionable_age": None}],
     dependents=False, missing=["pensions[2].name", "pensions[2].reckonable_service", "pensions[2].normal_pensionable_age"])
case("I08", "My name is on the application so I'm the applicant. I haven't had a job since 2022. Jobseeker's payment is €232 a week. I live with my mother and don't pay rent. I spend about €45 a week on food and €20 a week on my phone and broadband. I have a loan from the credit union of €5,000 outstanding. My husband says he has a pension but I don't know the scheme.",
     completed_by="Applicant", income={"social_welfare": 232.0}, expenses={"food_housekeeping": 45.0, "telephone_utilities": 20.0},
     assets=None, debts=[5000], pensions=None, dependents=None, missing=["assets", "pensions", "dependents"])
case("I09", "I am the applicant. Gross salary is €85,000 a year. After tax and USC I net about €5,100 a month. Mortgage is €2,100 a month and the property tax is €400 a year. Childcare costs €1,200 a month for our two toddlers. Life assurance €70 a month. We have €85,000 in savings, a rental property worth €300,000 with €150,000 owing, and our home worth €650,000 with €320,000 owing. I have a defined contribution occupational pension with Zurich, 12 years, retiring at 65.",
     completed_by="Applicant", income={"net_earnings": 1176.92}, expenses={"rent_mortgage": 484.62, "property_charges_tax": 7.69, "childcare": 276.92, "life_other_insurance": 16.15},
     assets=[85000, 300000, 650000], debts=[150000, 320000], pensions=[{"name": "Zurich", "type": "Defined contribution / PRSA", "reckonable_service": "12 years", "normal_pensionable_age": "65"}],
     dependents=True, missing=["dependents.details"])
case("I10", "I pay my ex €250 a week maintenance for the kids, 11 and 13. I'm a carpenter and clear about €620 a week. I pay €200 a week rent. Car insurance is €900 a year and fuel is €50 a week. I have a van worth €8k. No savings. I'm the respondent. I have no pension. I owe the revenue €6,000.",
     completed_by="Respondent", income={"net_earnings": 620.0}, expenses={"maintenance_paid": 250.0, "rent_mortgage": 200.0, "vehicle_insurance": 17.31, "fuel": 50.0},
     assets=[8000], debts=[6000], pensions=[], dependents=True, missing=["dependents.details"])
case("I11", "Applicant here. Income: €1,950 a month from my job, nothing else. Outgoings are the mortgage at €780 a month, €35 a week on food, €60 a month for electricity and €45 a month for the car insurance. The house is worth €240,000. We owe the bank €170,000. Savings are €3,000. My pension: Civil Service, 9 years, age 66. We have a daughter, 6.",
     completed_by="Applicant", income={"net_earnings": 450.0}, expenses={"rent_mortgage": 180.0, "food_housekeeping": 35.0, "electricity": 13.85, "vehicle_insurance": 10.38},
     assets=[240000, 3000], debts=[170000], pensions=[{"name": None, "type": "Defined benefit", "reckonable_service": "9 years", "normal_pensionable_age": "66"}],
     dependents=True, missing=["dependents.details", "pensions[1].name"])
case("I12", "I'm the respondent. I earn about €700 a week net. Everything else is complicated and I would rather discuss it with my solicitor.",
     completed_by="Respondent", income={"net_earnings": 700.0}, expenses=None, assets=None, debts=None, pensions=None, dependents=None,
     missing=["expenses", "assets", "pensions", "debts", "dependents"])
case("I13", "I receive rental income of €900 a month from an apartment worth €280,000 (mortgage balance €120,000). I also get a carer's allowance of €220 a week for my father. My wife works and earns €3,000 a month. I pay my own health insurance, €90 a month. No children. I own a share portfolio worth €40k. I have a PRSA but have not looked at it in years. I'm the applicant.",
     completed_by="Applicant", income={"other_income": 207.69, "social_welfare": 220.0}, expenses={"life_other_insurance": 20.77},
     assets=[280000, 40000], debts=[120000], pensions=[{"name": None, "type": "Defined contribution / PRSA", "reckonable_service": None, "normal_pensionable_age": None}],
     dependents=False, missing=["pensions[1].name", "pensions[1].reckonable_service", "pensions[1].normal_pensionable_age"])
case("I14", "I am the applicant and I have no debts. I'm paid €1,300 every fortnight, after tax. I pay €220 a week in rent, €50 a week for food, and €18 a week for my gym membership. I rent so I own no property, but I have €9,500 in savings and a 2015 Toyota worth €5k. No pension, no children.",
     completed_by="Applicant", income={"net_earnings": 650.0}, expenses={"rent_mortgage": 220.0, "food_housekeeping": 50.0, "memberships": 18.0},
     assets=[9500, 5000], debts=[], pensions=[], dependents=False, missing=[])
with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "intake_cases.jsonl"), "w") as f:
    for c in C:
        f.write(json.dumps(c) + "\n")
print(len(C), "cases")
