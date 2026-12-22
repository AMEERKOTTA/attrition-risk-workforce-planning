# %% [markdown]
# # 04 Attrition risk and 2027 workforce plan
# Runs on the gold layer from notebook 03.
#
# **Part A: Attrition risk.** A logistic regression predicts the chance that an employee
# resigns in the next 12 months, from work factors HR can act on (tenure, first year, pay band, grade,
# overtime, absence, rating, department, location). Results are published **only at team
# level** (department x location, minimum 5 people), never as a list of named individuals.
# Gender and nationality are deliberately **excluded** from the model to avoid building bias
# into decisions.
#
# **Part B: 2027 headcount forecast.** A stock-and-flow model: next month's headcount =
# this month's headcount + forecast hires - expected leavers, under three scenarios.

# %% tags=["parameters"]
SOURCE = "lakehouse"        # "lakehouse" in Fabric, or "csv" to run anywhere with plain Python
CSV_PATH = "data/gold"      # gold tables exported as CSV (used when SOURCE = "csv")
OUTPUT_PATH = "outputs"     # where CSV outputs go when SOURCE = "csv"
TABLE_FORMAT = "delta"
AS_OF_DATE = "2026-11-30"
MIN_GROUP_SIZE = 5
FORECAST_END = "2027-12-31"

# %%
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score, average_precision_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler


import os


def load(name):
    if SOURCE == "csv":
        return pd.read_csv(os.path.join(CSV_PATH, f"{name}.csv"))
    return spark.table(name).toPandas()


def save_pd(pdf, name):
    if SOURCE == "csv":
        os.makedirs(OUTPUT_PATH, exist_ok=True)
        pdf.to_csv(os.path.join(OUTPUT_PATH, f"{name}.csv"), index=False)
    else:
        (spark.createDataFrame(pdf).write.mode("overwrite").format(TABLE_FORMAT)
         .option("overwriteSchema", "true").saveAsTable(name))
    print(f"{name:<32} {len(pdf):>6,} rows")


emp = load("gold_dim_employee")
hours = load("gold_fact_monthly_hours")
absn = load("gold_fact_absence")
snap = load("gold_fact_headcount_monthly")
for c in ["IsUnplanned"]:
    absn[c] = absn[c].astype(str).str.lower().isin(["true", "1"])
for c in ["IsActiveAtMonthEnd", "IsHire", "IsLeaver"]:
    snap[c] = snap[c].astype(str).str.lower().isin(["true", "1"])
for c in ["HireDate", "ExitDate", "DateOfBirth"]:
    emp[c] = pd.to_datetime(emp[c])
hours["MonthStart"] = pd.to_datetime(hours["MonthStart"])
absn["StartDate"] = pd.to_datetime(absn["StartDate"])
snap["MonthEnd"] = pd.to_datetime(snap["MonthEnd"])
as_of = pd.Timestamp(AS_OF_DATE)

# %% [markdown]
# ## Part A: build a training set at a reference date
# For a reference date R, take everyone active at R, describe them using only data known
# at R, and label them 1 if they resigned within the following 12 months.

# %%
NUMERIC = ["TenureYears", "Age", "PerformanceRating", "GradeNum",
           "AvgOvertimeHrs6M", "UnplannedAbsenceDays12M"]
CATEGORICAL = ["Department", "Location", "SalaryBand", "FirstYear", "SafetyCritical", "IsManager"]


def features_at(ref):
    ref = pd.Timestamp(ref)
    act = emp[(emp.HireDate <= ref) & (emp.ExitDate.isna() | (emp.ExitDate > ref))].copy()
    act["TenureYears"] = (ref - act.HireDate).dt.days / 365.25
    act["Age"] = (ref - act.DateOfBirth).dt.days / 365.25
    act["GradeNum"] = act.Grade.str.extract(r"(\d+)").astype(float)
    act["FirstYear"] = np.where(act.TenureYears < 1, "Yes", "No")
    h = hours[(hours.MonthStart > ref - pd.DateOffset(months=6)) & (hours.MonthStart <= ref)]
    act = act.merge(h.groupby("EmployeeID").OvertimeHours.mean().rename("AvgOvertimeHrs6M"), on="EmployeeID", how="left")
    a = absn[(absn.StartDate > ref - pd.DateOffset(months=12)) & (absn.StartDate <= ref) & absn.IsUnplanned]
    act = act.merge(a.groupby("EmployeeID").Days.sum().rename("UnplannedAbsenceDays12M"), on="EmployeeID", how="left")
    act[["AvgOvertimeHrs6M", "UnplannedAbsenceDays12M"]] = act[["AvgOvertimeHrs6M", "UnplannedAbsenceDays12M"]].fillna(0)
    act["Resigned12M"] = ((act.ExitType == "Voluntary") & (act.ExitDate > ref) &
                          (act.ExitDate <= ref + pd.DateOffset(months=12))).astype(int)
    for c in ["SafetyCritical", "IsManager"]:
        act[c] = act[c].astype(str)
    return act


train = pd.concat([features_at("2023-11-30"), features_at("2024-11-30")])   # learn from two past years
test = features_at("2025-11-30")                                             # check on a year the model has not seen
print(f"Training rows: {len(train):,} (resignation rate {train.Resigned12M.mean():.1%})")
print(f"Test rows:     {len(test):,} (resignation rate {test.Resigned12M.mean():.1%})")

# %% [markdown]
# ## Train and evaluate

# %%
model = Pipeline([
    ("prep", ColumnTransformer([
        ("num", StandardScaler(), NUMERIC),
        ("cat", OneHotEncoder(handle_unknown="ignore", drop="first"), CATEGORICAL)])),
    ("lr", LogisticRegression(max_iter=2000, C=0.5)),   # unweighted, so scores are realistic probabilities
])
model.fit(train[NUMERIC + CATEGORICAL], train.Resigned12M)
p_test = model.predict_proba(test[NUMERIC + CATEGORICAL])[:, 1]
auc = roc_auc_score(test.Resigned12M, p_test)
ap = average_precision_score(test.Resigned12M, p_test)

# How much better than random is the top 20% of risk?
test = test.assign(p=p_test)
top = test.nlargest(int(len(test) * 0.2), "p")
capture = top.Resigned12M.sum() / test.Resigned12M.sum()
print(f"ROC AUC {auc:.2f} | average precision {ap:.2f} (base rate {test.Resigned12M.mean():.2f}) | "
      f"top 20% highest-risk group contains {capture:.0%} of actual resignations")

# Refit on all three years before scoring today's workforce
model.fit(pd.concat([train, test])[NUMERIC + CATEGORICAL], pd.concat([train, test]).Resigned12M)

# %% [markdown]
# ## What drives resignation risk
# Odds ratio > 1 raises risk, < 1 lowers it. Numeric factors are per one standard deviation.

# %%
names = NUMERIC + list(model.named_steps["prep"].named_transformers_["cat"].get_feature_names_out(CATEGORICAL))
coefs = model.named_steps["lr"].coef_[0]
labels = {"TenureYears": "Tenure (years)", "Age": "Age", "MonthlySalaryAED": "Monthly salary",
          "PerformanceRating": "Performance rating", "GradeNum": "Grade",
          "AvgOvertimeHrs6M": "Overtime (6-month avg)", "UnplannedAbsenceDays12M": "Unplanned absence days (12M)"}
drivers = pd.DataFrame({"Factor": [labels.get(n, n.replace("FirstYear_Yes", "First year of service").replace("_", ": ", 1)) for n in names],
                        "Coefficient": coefs, "OddsRatio": np.exp(coefs)})
drivers["Direction"] = np.where(drivers.Coefficient > 0, "Raises risk", "Lowers risk")
drivers["Strength"] = drivers.Coefficient.abs()
drivers = drivers.sort_values("Strength", ascending=False).reset_index(drop=True)
drivers["Rank"] = drivers.index + 1
print(drivers.head(10).to_string(index=False, formatters={"Coefficient": "{:.2f}".format, "OddsRatio": "{:.2f}".format, "Strength": "{:.2f}".format}))

# %% [markdown]
# ## Score today's workforce, publish at team level only

# %%
now = features_at(AS_OF_DATE)
now["p"] = model.predict_proba(now[NUMERIC + CATEGORICAL])[:, 1]
team = (now.groupby(["Department", "Location"])
        .agg(Headcount=("EmployeeID", "count"), AvgRiskScore=("p", "mean"), ExpectedLeavers12M=("p", "sum"),
             AvgOvertimeHrs6M=("AvgOvertimeHrs6M", "mean"), AvgTenureYears=("TenureYears", "mean"))
        .reset_index())
team = team[team.Headcount >= MIN_GROUP_SIZE].copy()          # privacy: no small groups
q = team.AvgRiskScore.quantile([0.5, 0.8]).values
team["AvgRiskScore"] = team.AvgRiskScore.round(3)
team["RiskBand"] = np.select([team.AvgRiskScore >= q[1], team.AvgRiskScore >= q[0]], ["High", "Medium"], "Low")
team["ExpectedLeavers12M"] = team.ExpectedLeavers12M.round(1)
team = team.sort_values("AvgRiskScore", ascending=False).reset_index(drop=True)
print(team.head(8).to_string(index=False))

model_card = pd.DataFrame([{
    "Model": "Logistic regression (12-month resignation)", "TrainedOn": "Reference dates 2023-11-30, 2024-11-30, 2025-11-30",
    "TestedOn": "Reference date 2025-11-30 (before refit)", "ROC_AUC": round(auc, 3), "AveragePrecision": round(ap, 3),
    "Top20PctCapture": round(capture, 3), "ExcludedFeatures": "Gender, nationality",
    "PublishedLevel": f"Department x location, minimum {MIN_GROUP_SIZE} people", "AsOfDate": AS_OF_DATE}])

# %% [markdown]
# ## Part B: 2027 headcount forecast (stock and flow)
# Inputs from the last 12 months: average monthly hires and the monthly attrition rate.
# Scenarios: **Base** (current trend), **Retention plan** (attrition cut by a quarter, for
# example through shift allowances in high-risk teams), **Hiring freeze** (hires halved).

# %%
monthly = (snap.groupby("MonthEnd")
           .agg(Headcount=("IsActiveAtMonthEnd", "sum"), Hires=("IsHire", "sum"), Leavers=("IsLeaver", "sum"))
           .reset_index().sort_values("MonthEnd"))
last12 = monthly[monthly.MonthEnd > as_of - pd.DateOffset(months=12)]
hires_per_month = last12.Hires.mean()
monthly_attr = (last12.Leavers / last12.Headcount.shift(1).fillna(last12.Headcount)).mean()
start_hc = int(monthly[monthly.MonthEnd == as_of].Headcount.iloc[0])
print(f"Start headcount {start_hc:,} | hires/month {hires_per_month:.1f} | monthly attrition {monthly_attr:.2%} "
      f"(~{1 - (1 - monthly_attr) ** 12:.1%} a year)")

scenarios = {"Base": (1.0, 1.0), "Retention plan": (1.0, 0.75), "Hiring freeze": (0.5, 1.0)}
months = pd.date_range(as_of + pd.offsets.MonthEnd(1), FORECAST_END, freq="ME")
rows = [{"MonthEnd": m, "Scenario": "Actual", "Headcount": float(h), "Hires": float(hi), "Leavers": float(lv)}
        for m, h, hi, lv in monthly[["MonthEnd", "Headcount", "Hires", "Leavers"]].itertuples(index=False)]
for name, (hire_mult, attr_mult) in scenarios.items():
    hc = float(start_hc)
    rows.append({"MonthEnd": as_of, "Scenario": name, "Headcount": hc, "Hires": None, "Leavers": None})
    for m in months:
        hires = hires_per_month * hire_mult
        leavers = hc * monthly_attr * attr_mult
        hc = hc + hires - leavers
        rows.append({"MonthEnd": m, "Scenario": name, "Headcount": round(hc, 1), "Hires": round(hires, 1), "Leavers": round(leavers, 1)})
forecast = pd.DataFrame(rows)
summary = forecast[forecast.MonthEnd == pd.Timestamp(FORECAST_END)][["Scenario", "Headcount"]]
print(summary.to_string(index=False))

# %%
team["Team"] = team.Department + " | " + team.Location
save_pd(team, "gold_attrition_team_risk")
save_pd(drivers[["Rank", "Factor", "Direction", "OddsRatio", "Coefficient"]], "gold_attrition_drivers")
save_pd(model_card, "gold_attrition_model_card")
save_pd(forecast.assign(MonthEnd=forecast.MonthEnd.dt.date), "gold_workforce_forecast")
