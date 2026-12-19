# MicroBiz AI 🇳🇬

### An AI agent that runs the paperwork of a Nigerian provision shop.
**Voice notes** (experimental) | Speak instead of type. Works in English and Nigerian Pidgin; Yoruba support is partial.

**Live demo:** [Open MicroBiz AI](https://microbiz-ai-b8lvem9tsvcae7zpvkx3dl.streamlit.app/) . **Demo video:** [Watch the demo](https://youtu.be/k7VD25EcNp8)

> **Meet Mama Ngozi.** She is a composite character, based on the kind of provision-shop owner MicroBiz AI is built for. She sells to dozens of customers a day, many on credit. Her books are a notebook, and her stock list is in her head.

**Built for the Build track:** a stock and sales tracker with a conversational ordering assistant for Nigerian provision shops.

Built by **Abdulmuiz Abdulazeez Arikewushola** for the Kwara AI Summit 2.0 AI Hackathon.

---

## 📸 Screenshots

| Confirm before saving | The agent's steps |
|---|---|
| ![Confirm card](screenshots/confirm-card.png) | ![Agent steps](screenshots/agent-steps.png) |

| Debts | Restock plan |
|---|---|
| ![Debts](screenshots/debts.png) | ![Restock table](screenshots/restock-table.png) |

| Restock: supplier message and WhatsApp | Dashboard |
|---|---|
| ![Supplier message and WhatsApp button](screenshots/restock-message.png) | ![Dashboard](screenshots/dashboard.png) |

---

## 🎯 The problem

A provision shop owner sells dozens of small items a day. Sales live in a notebook, stock lives in
her head, and debts live in memory. Three things quietly cost her money:

1. **She sells on credit and forgets who owes what.**
2. **She runs out of fast-selling items** (bread, milk, water) before she notices.
3. **Software that needs forms and menus is too slow** in the middle of a busy afternoon.

## 💡 The solution

MicroBiz AI is an **agent**, not just a chatbot. The owner talks to it the way she talks to her
customers, by typing (or by voice note):

> *“I don sell 3 Peak Milk and 1 Agege bread to Ada. She go pay later.”*

The agent works out the products, checks the stock, prices the sale from inventory, and
prepares a **confirmation card**. One tap on **Confirm** and the sale is saved, stock is reduced,
and Ada's debt is tracked. It also warns that bread is now out of stock and offers to draft the
supplier order for WhatsApp.

## ✨ What the agent can do

| Capability | How it works |
|---|---|
| **Record sales from plain language** | Understands several items in one sentence, matches names like “milk” or “bread” to inventory, handles paid / credit / part-payment, then asks the owner to confirm |
| **Track debts** | Credit sales and repayments are tracked per customer; ask “who dey owe me?” |
| **Collect money** | Drafts a polite WhatsApp reminder with the exact amount owed |
| **Plan restocking** | Finds low-stock items, suggests quantities from the last 7 days of sales, estimates cost, drafts the supplier message |
| **Answer business questions** | Revenue, gross profit, top products, stock levels, always from the database |
| **Voice notes** (experimental) | Speak instead of type. Works in English and Nigerian Pidgin; Yoruba support is partial |
| **Show its work** | Every answer has a “How I worked this out” panel listing each tool the agent called |

The dashboard, manual sales entry, inventory and debts pages also work without the AI.

## 🏗️ How the agent works

```mermaid
flowchart LR
    O["Shop owner<br/>text or voice<br/>English / Pidgin / Yoruba"] --> A["Gemini agent<br/>plans and calls tools"]
    A -->|"read tools"| R[("SQLite<br/>figures calculated in SQL")]
    A -->|"propose_sale<br/>propose_payment"| C["Confirmation card"]
    A -->|"draft_restock_plan<br/>draft_debt_reminder"| W["WhatsApp-ready message"]
    C -->|"Owner taps Confirm"| X["actions.py<br/>validated, atomic write"]
    X --> R
```

The agent loops: it reads the owner's message, decides which tools to call, reads the results,
and calls more tools until it can answer (up to 6 steps). It has **11 tools**: 7 read the shop,
2 draft messages, and 2 prepare actions. Examples of a single request:

- *Sale:* `propose_sale` → low-stock warning → offers `draft_restock_plan`
- *Collections:* `list_debtors` → `draft_debt_reminder` for each customer
- *Insights:* `get_business_summary` → `get_product_performance` → `list_low_stock`

### 🔐 Safe by design (why you can trust the numbers)

- **The AI never does arithmetic.** Totals, gross profit, debts and restock costs come from SQL and
  Python. The model only chooses tools and explains results.
- **The AI cannot write to the database.** `ai.py` does not import any write function. The
  `propose_*` tools only validate and prepare a card. Only the **Confirm** button calls
  `actions.execute_action`.
- **Writes are validated and atomic.** Stock is checked, a multi-item sale saves all lines or none,
  and overselling and overpayment are rejected.
- **Restock and reminder cards are guaranteed.** If the model skips the right tool for a clear
  restock or reminder request, the app runs it, so the owner always gets the card.
- **Honest labelling.** Demonstration records are marked, and net profit is not reported because
  expenses are not recorded.

## 🛠️ Tech stack

Python · Streamlit · SQLite · Pandas · Altair · Google Gemini API (function calling + audio input)

## 📁 Project structure

```text
MicroBiz-AI/
├── app.py            # navigation, theme, demo reset
├── ai.py             # the agent: system prompt, tool declarations, tool loop
├── actions.py        # runs a CONFIRMED action (never imported by ai.py)
├── queries.py        # all SQL reads and the validated writes
├── db.py             # schema, migration, demo data
├── messages.py       # WhatsApp message templates
├── formatting.py
├── views/            # dashboard, assistant, sales, inventory, debts, agent_ui
├── screenshots/
├── tests/test_backend.py
└── requirements.txt
```

## 🚀 Run it locally

```bash
git clone https://github.com/Torshaw/MicroBiz-AI.git
cd MicroBiz-AI
pip install -r requirements.txt
```

Create a `.env` file next to `app.py`:

```env
GEMINI_API_KEY=your_actual_api_key
```

```bash
streamlit run app.py
```

The demo shop is created automatically on first launch.
Use **Demo tools → Reset demo data** in the sidebar to start fresh.

## ☁️ Deploy (Streamlit Community Cloud)

1. Push the repo to GitHub (the `.env` file and the database are git-ignored).
2. On share.streamlit.io choose the repo and `app.py`.
3. In **App settings → Secrets** add `GEMINI_API_KEY = "..."`.
4. Open the link in a private window to check it works.

## 🎬 Try these

| Say this | What happens |
|---|---|
| `Sold 3 Peak Milk and 1 Agege bread to Ada. She go pay later.` | Sale card with total and “Ada owes”, plus an out-of-stock warning for bread |
| `Sell 1 oil` | Asks which oil (Kings Palm Oil or Power Oil) |
| `Wetin I need to restock?` | Restock table, estimated cost, supplier message and WhatsApp button |
| `Who dey owe me money? Write them reminder.` | Debtors listed, a reminder card per customer |
| `Mama Tunde don pay 3000` | Payment card, confirm to reduce her debt |
| `Which product gives me the most gross profit?` | Answer from SQL figures |
| 🎙️ Voice note: “I don sell two bread to Tunde” | Agent transcribes and prepares the sale (experimental) |

## 🧪 Testing

`tests/test_backend.py` covers seeding, name matching, credit and repayments, atomic rollback,
stock and overpayment validation, the restock plan, migration from an older database, and that the
agent's proposal tools never write to the database. Run it with no API key needed:

```bash
python tests/test_backend.py
```

## 🌍 Roadmap

- Customer phone numbers for one-tap WhatsApp reminders
- Operating expenses, so net profit can be reported
- Supplier price lists and a low-data (offline-first) mode
- Multi-shop accounts

---

*Built for the Kwara AI Summit 2.0 AI Hackathon.*