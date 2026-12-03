# FDA medication list

`drugs.csv` powers the medication name suggestions and strength buttons on PillPal's
add-medication form.

| | |
|---|---|
| **Source** | U.S. Food and Drug Administration, [National Drug Code (NDC) Directory](https://www.fda.gov/drugs/drug-approvals-and-databases/national-drug-code-directory) (`product.txt` inside [ndctext.zip](https://www.accessdata.fda.gov/cder/ndctext.zip)) |
| **License** | Public domain (U.S. government work) |
| **Built** | see `metadata.json` (date, row counts) |

## What's in `drugs.csv`

One row per generic name (e.g. *Lisinopril*) and one row per brand name (e.g. *Zestril*,
which points to its generic).

| Column | Meaning |
|---|---|
| `name` | Name shown to the user |
| `kind` | `generic` or `brand` |
| `generic` | For brands, the generic it contains |
| `rx_otc` | `Rx`, `OTC`, or `OTC/Rx` |
| `forms` | Most common dosage forms, `\|`-separated (e.g. `Tablet\|Solution`) |
| `strengths` | Most common strengths, smallest first (e.g. `2.5 mg\|5 mg\|10 mg`) |
| `products` | Number of FDA-listed products. Used to show common medications first |

## How it was made (`build.py`)

From about 117,000 FDA product listings, the script:

1. keeps human prescription and over-the-counter drugs
2. drops homeopathic and discontinued products, medical gases, and skin-only products
   (mostly sunscreens and hand sanitizers), keeping ways people take medicine at home:
   by mouth, inhaled, injected, eye/ear/nose drops, patches
3. cleans names ("Metformin HCl ER 500 mg Tablets" → "Metformin Hydrochloride") and merges duplicates
4. writes strengths the way labels do ("0.025 mg", not ".025 mg"; "mcg", not "ug")

To refresh with the latest FDA data (it changes regularly):

```bash
python -m drugdata.build
```

## Limits

- An NDC listing does **not** mean the FDA approved the drug. Some listed products are
  unapproved or marketed under other rules.
- Suggestions are a typing shortcut. The user must check them against their prescription
  label, and the form says so.
- U.S. products only.
