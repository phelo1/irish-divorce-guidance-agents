"""Field model for the Circuit Court Affidavit of Means (Form 37A), as set out in S.I. No. 516 of 2026
(Circuit Court Rules (Family Law) 2026, in force 23 November 2026). Sections A-G follow the form.

Section A (case details) and G (jurat, completed before a solicitor/commissioner) are not drafted by the agent.
The intake drafter fills B-F and the 'completed by' box, and asks for what is missing.
Amounts are euro per week in B (the form's unit) and total euro in C and E.
"""
INCOME = {
    "net_earnings": "Total net earnings (gross earnings minus deductions incl. tax)",
    "social_welfare": "Total social welfare payments received",
    "working_family_payment": "Working family payment",
    "pension_income": "Income from pensions",
    "maintenance_received": "Child / spousal maintenance received",
    "other_income": "Other income",
}
EXPENSES = {
    "rent_mortgage": "Rent (minus any housing supports) / mortgage payment",
    "property_charges_tax": "Property service / management charge / property tax",
    "mortgage_protection": "Mortgage protection insurance",
    "repairs_maintenance": "Repair and maintenance",
    "home_insurance": "Home insurance",
    "electricity": "Electricity",
    "heating": "Heating (gas, oil etc.)",
    "telephone_utilities": "Telephone / other utilities",
    "tv_streaming": "Television and streaming expenses",
    "food_housekeeping": "Food / housekeeping",
    "clothing_footwear": "Clothing / footwear",
    "life_other_insurance": "Life assurance / other insurance",
    "memberships": "Memberships / professional subscriptions",
    "pension_contributions": "Pension contributions",
    "medical": "Medical costs",
    "maintenance_paid": "Child / spousal maintenance paid",
    "personal_loans": "Personal loan repayments",
    "dental": "Dental / orthodontic",
    "counselling": "Counselling",
    "childcare": "Childcare costs",
    "education": "Educational costs",
    "child_clothing": "Child: clothing / footwear",
    "child_medical": "Child: medical costs",
    "child_maintenance": "Child maintenance payments",
    "child_dental": "Child: dental / orthodontic",
    "child_counselling": "Child: counselling",
    "public_transport": "Public transport costs",
    "fuel": "Fuel costs",
    "vehicle_tax": "Vehicle tax",
    "vehicle_insurance": "Vehicle insurance",
    "vehicle_loan": "Vehicle loan repayments",
    "other_expenses": "Other expenses",
}
PENSION_FIELDS = {
    "name": "Name of pension scheme",
    "type": "Type of pension",
    "reckonable_service": "Period of reckonable service",
    "normal_pensionable_age": "Normal pensionable age",
}
# What a minimally complete draft needs. Each is a (field_id, section, question) triple used to ask for missing data.
REQUIRED = [
    ("completed_by", "A", "Are you the Applicant or the Respondent in the case?"),
    ("income", "B", "What is your income per week (net earnings, social welfare, pensions, maintenance received, other)?"),
    ("expenses", "B", "What do you spend per week (housing, utilities, food, insurance, transport, children)?"),
    ("assets", "C", "What assets do you hold (home, savings, vehicles, investments, business) and what is each worth?"),
    ("pensions", "D", "Do you have any pension (occupational, PRSA, AVC)? If so, the scheme name, type, reckonable service and normal pensionable age."),
    ("debts", "E", "Do you have any debts or liabilities (mortgage balance, loans, credit cards)? What is owed on each?"),
    ("dependents", "F", "Are you aware of any income, assets, debts or expenses of a dependent member of the family (for example a child)?"),
]
NOT_DRAFTED = {"A": "Office completion and case numbers", "G": "Jurat: completed before a practising solicitor or commissioner for oaths"}
SOURCE = "S.I. No. 516 of 2026, Circuit Court Rules (Family Law) 2026, Schedule: Form 37A"
