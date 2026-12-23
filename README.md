# Attrition Risk & Workforce Planning

**Which teams are most likely to lose people in the next 12 months, and what will headcount look like at the end of 2027?** This project answers both for Dunecrest Transport, a fictional UAE transport and logistics operator with about 1,450 employees. It combines a transparent resignation-risk model with a scenario-based headcount forecast, both delivered in Power BI for HR business partners.

![Headcount forecast](docs/images/forecast.png)

> All data is synthetic and Dunecrest Transport is a fictional company. The model runs on the gold layer of the [HR Data Platform on Microsoft Fabric](https://github.com/AMEERKOTTA/hr-data-platform-microsoft-fabric). A CSV export of that layer is included, so you can run everything here without Fabric.

---

## Contents
1. [Business problem](#1-business-problem)
2. [Project charter](#2-project-charter)
3. [How it was built](#3-how-it-was-built)
4. [Results](#4-results)
5. [The Power BI report](#5-the-power-bi-report)
6. [How to open the dashboard](#6-how-to-open-the-dashboard)
7. [How to run the model](#7-how-to-run-the-model)
8. [Repository structure](#8-repository-structure)

---

## 1. Business problem

Dunecrest loses about **18% of its workforce a year**, mostly in its shift-based fleet maintenance and fleet operations teams, while the business needs headcount to keep growing. HR finds out about resignations when they happen, which is too late. Leadership wants two things:

- **Where to act:** which teams to focus retention effort on now.
- **What's coming:** a headcount outlook to the end of 2027 under different decisions.

## 2. Project charter

| | |
|---|---|
| **Sponsor** | Chief HR Officer |
| **Users** | HR business partners, workforce planning |
| **Informed** | Line managers (team-level results only, never individual scores) |
| **Goal** | Focus retention effort where risk is highest, and give leadership a 2027 headcount outlook with scenarios |
| **In scope** | 12-month resignation model · team-level risk · risk drivers · 2027 forecast with three scenarios · Power BI report |
| **Out of scope** | Lists of individuals at risk · automated decisions about people · pay modelling |
| **Milestones** | 1. Ethics and privacy rules agreed with HR → 2. Training data built at past reference dates → 3. Model tested on an unseen year → 4. Team-level outputs and forecast → 5. Power BI report and walkthrough with HR |
| **Key risks** | **Bias:** gender and nationality excluded from the model · **Privacy:** results only for groups of 5+ people · **Over-trust:** model accuracy shown in the report itself |
| **Success measures** | Model beats random targeting on an unseen year · HR uses the report in quarterly retention planning |

## 3. How it was built

The whole project is one notebook, [`04_attrition_risk_workforce_plan`](notebooks/04_attrition_risk_workforce_plan.ipynb), which reads four gold tables: employees, monthly hours, absence and the monthly headcount snapshot.

### Part A: resignation-risk model

**1. Build training examples at past dates.** For a reference date, take everyone employed that day and describe them **only with information known at that date**, so nothing leaks from the future. Then label who resigned in the following 12 months.

| Reference date | Used for | Employees | Resigned within 12 months |
|---|---|---:|---:|
| 30 Nov 2023 + 30 Nov 2024 | Training | 2,203 | 11.0% |
| 30 Nov 2025 | Testing (unseen year) | 1,278 | 10.2% |
| 30 Nov 2026 | Scoring today's workforce | 1,445 | (future) |

**2. Features HR can act on:** tenure, first year of service, age, grade, salary band, performance rating, average overtime over 6 months, unplanned absence days over 12 months, department, location, manager flag, safety-critical role.
**Deliberately excluded:** gender and nationality, so the model can't build bias into decisions.

**3. Model:** logistic regression with scaled numeric features and one-hot encoded categories. It was chosen over more complex models because **HR can see and question every driver**. The probabilities are left unweighted, so they read as real chances (about 10%, not inflated).

**4. Test honestly:** train on 2023 and 2024, measure on 2025, then refit on all three years before scoring November 2026.

**5. Publish responsibly:** individual scores are averaged into **department x location teams**. Teams with fewer than 5 people are removed, and no individual score is ever saved.

### Part B: 2027 headcount forecast

A **stock-and-flow** model: *next month = this month + hires − leavers*. Its inputs come from the last 12 months: **34.6 hires a month**, **1.53% monthly attrition** (about 17% a year), and a starting point of **1,445** people.

| Scenario | Assumption |
|---|---|
| Base | Current hiring and attrition continue |
| Retention plan | Attrition falls by a quarter, for example through shift allowances in the high-risk teams from Part A |
| Hiring freeze | Hires are halved |

## 4. Results

### How good is the model?
| Measure (unseen 2025 year) | Value |
|---|---:|
| ROC AUC | 0.59 |
| Share of actual resignations in the top 20% of predicted risk | **34%** (1.7 times better than random) |

That is useful for **deciding which teams to focus on**, and not good enough to make decisions about individuals. That's why results are published at team level only.

### What drives resignation risk
![Risk drivers](docs/images/drivers.png)

Being in the **first year of service** raises the odds of resigning by about 27%. **Fleet Maintenance** carries the highest department risk. Higher salary bands, longer tenure and better performance ratings all lower the risk.

### Where to act first
![Highest-risk teams](docs/images/team_risk.png)

Across 59 teams the model expects about **159 resignations** in the next 12 months. **13 teams** are flagged high risk, led by Fleet Maintenance, where average overtime is about **18 hours a month**, compared with 4 to 5 hours in office roles.

### What it means for 2027
| Scenario | Headcount Dec 2027 |
|---|---:|
| Base | 1,592 |
| Retention plan | **1,663** |
| Hiring freeze | 1,387 |

The retention plan is worth about **71 extra people** by the end of 2027 without any extra hiring. That is the business case for acting on Part A.

## 5. The Power BI report

| Page | What it shows |
|---|---|
| Risk Overview | Expected leavers, average risk, high-risk teams, risk by team, department and location, and a list of teams to act on first |
| Drivers & Model | Every driver's effect on the odds of resigning, the model card (training, testing, excluded features, publishing rules) and how to read it |
| Workforce Plan | Actual headcount to Nov 2026, the three scenarios to Dec 2027, the end-2027 comparison and the scenario assumptions |

The report follows the Dunecrest brand theme, with a synced filter pane (department, location, risk band, scenario) and page navigation.

## 6. How to open the dashboard

You only need **Power BI Desktop**, which is free.

1. **Download the project:** click the green **Code** button → **Download ZIP**.
2. **Extract** the ZIP first (right-click → **Extract All**). Don't double-click the `.pbip` while it is still inside the ZIP: Windows copies only that one file to a temp folder, and Power BI reports `definition.pbir` as missing. Extract to `C:\`, so you have `C:\attrition-risk-workforce-planning-main\`.
3. **Install Power BI Desktop** from the Microsoft Store if you don't have it.
4. **Turn on project files:** go to **File → Options and settings → Options → Preview features**, tick **Power BI Project (.pbip) save option** and **Store reports using enhanced metadata format (PBIR)**, then restart.
5. **Open** `C:\attrition-risk-workforce-planning-main\powerbi\Dunecrest Attrition Risk.pbip`.
6. Click **Refresh** on the Home ribbon.

> **Extracted somewhere else?** Go to **Home → Transform data → Edit parameters**, set **DataFolder** to your `powerbi\data\` folder (keep the backslash at the end), then click **Apply changes**.

## 7. How to run the model

**Without Fabric (plain Python):**
```bash
pip install pandas scikit-learn
python tools/run_local.py
```
This reads `data/gold/*.csv` and writes the results to `outputs/`.

**In Microsoft Fabric:** run the [HR Data Platform](https://github.com/AMEERKOTTA/hr-data-platform-microsoft-fabric) notebooks first, then import `notebooks/04_attrition_risk_workforce_plan.ipynb` into the same lakehouse and run it. With `SOURCE = "lakehouse"`, it reads and writes Delta tables (`gold_attrition_team_risk`, `gold_attrition_drivers`, `gold_attrition_model_card`, `gold_workforce_forecast`).

## 8. Repository structure

```
├── notebooks/04_attrition_risk_workforce_plan.ipynb   Fabric notebook
├── src/04_attrition_risk_workforce_plan.py            Same code as plain Python
├── tools/run_local.py                                 Runs it locally on the CSV exports
├── data/gold/                                         Gold-layer tables exported as CSV (model input)
├── outputs/                                           Team risk, drivers, model card, forecast (model output)
├── powerbi/
│   ├── Dunecrest Attrition Risk.pbip                    Open this in Power BI Desktop
│   ├── Dunecrest Attrition Risk.Report/                 Report pages (PBIR)
│   ├── Dunecrest Attrition Risk.SemanticModel/          Tables and DAX measures (TMDL)
│   └── data/                                          CSVs the report reads
└── docs/images/                                       Charts used in this README
```

## Tech stack
Python · pandas · scikit-learn · Microsoft Fabric notebooks · Delta Lake · Power BI (DAX, TMDL, PBIR)

---
**Author:** Ameer Shahul Hameed Kotta · [LinkedIn](https://www.linkedin.com/in/ameer-shahul-hameed-kotta-634688176/)
