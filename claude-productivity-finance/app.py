"""
Claude Productivity & Finance Assistant
A Streamlit chat interface powered by Claude with productivity and finance tools.
"""

import os
import anthropic
import streamlit as st
from datetime import datetime

# ─── PAGE CONFIG ─────────────────────────────────────────────────────────────

st.set_page_config(
    page_title="Claude Productivity & Finance",
    page_icon="🤖",
    layout="wide",
)

# ─── SESSION STATE ───────────────────────────────────────────────────────────

if "chat_history" not in st.session_state:
    st.session_state.chat_history = []     # [{"role": str, "content": str}]
if "api_messages" not in st.session_state:
    st.session_state.api_messages = []     # full messages list for Claude API
if "tasks" not in st.session_state:
    st.session_state.tasks = []
if "expenses" not in st.session_state:
    st.session_state.expenses = []

# ─── CLIENT ──────────────────────────────────────────────────────────────────

api_key = os.environ.get("ANTHROPIC_API_KEY")
if not api_key:
    st.error("⚠️ **ANTHROPIC_API_KEY** environment variable is not set.")
    st.info("Set it with: `export ANTHROPIC_API_KEY=your_key_here`")
    st.stop()

client = anthropic.Anthropic(api_key=api_key)

# ─── TOOL DEFINITIONS ────────────────────────────────────────────────────────

TOOLS = [
    {
        "name": "manage_tasks",
        "description": (
            "Manage the user's task list. "
            "Actions: add (create task), list (show all), "
            "complete (mark done), delete (remove by ID)."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "enum": ["add", "list", "complete", "delete"],
                    "description": "Action to perform",
                },
                "title": {
                    "type": "string",
                    "description": "Task title (required for add)",
                },
                "task_id": {
                    "type": "integer",
                    "description": "Task ID (required for complete/delete)",
                },
                "priority": {
                    "type": "string",
                    "enum": ["low", "medium", "high"],
                    "description": "Priority level (default: medium)",
                },
                "due_date": {
                    "type": "string",
                    "description": "Due date in YYYY-MM-DD format",
                },
            },
            "required": ["action"],
        },
    },
    {
        "name": "manage_expenses",
        "description": (
            "Track the user's expenses. "
            "Actions: add (log expense), list (all entries), "
            "summary (totals by category), delete (remove by ID)."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "enum": ["add", "list", "summary", "delete"],
                    "description": "Action to perform",
                },
                "amount": {
                    "type": "number",
                    "description": "Amount in dollars (required for add)",
                },
                "category": {
                    "type": "string",
                    "description": "Category e.g. food, transport, housing, entertainment, healthcare, utilities",
                },
                "description": {"type": "string", "description": "Brief description"},
                "date": {
                    "type": "string",
                    "description": "Date in YYYY-MM-DD format (defaults to today)",
                },
                "expense_id": {
                    "type": "integer",
                    "description": "Expense ID (required for delete)",
                },
            },
            "required": ["action"],
        },
    },
    {
        "name": "financial_calculator",
        "description": (
            "Perform financial calculations: compound interest, loan payments, "
            "ROI, retirement savings projection, break-even analysis."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "calculation_type": {
                    "type": "string",
                    "enum": [
                        "compound_interest",
                        "loan_payment",
                        "roi",
                        "retirement_savings",
                        "break_even",
                    ],
                    "description": "Type of calculation",
                },
                "principal": {"type": "number", "description": "Initial amount ($)"},
                "annual_rate": {"type": "number", "description": "Annual rate (%)"},
                "years": {"type": "number", "description": "Time period in years"},
                "compounds_per_year": {
                    "type": "integer",
                    "description": "Compounding frequency per year (default 12 = monthly)",
                },
                "loan_amount": {"type": "number", "description": "Total loan amount"},
                "loan_term_years": {"type": "number", "description": "Loan term in years"},
                "cost": {"type": "number", "description": "Initial cost (for ROI)"},
                "revenue": {"type": "number", "description": "Final value/revenue (for ROI)"},
                "current_savings": {
                    "type": "number",
                    "description": "Current savings balance (for retirement)",
                },
                "monthly_contribution": {
                    "type": "number",
                    "description": "Monthly savings amount (for retirement)",
                },
                "fixed_costs": {
                    "type": "number",
                    "description": "Monthly fixed costs (for break-even)",
                },
                "price_per_unit": {
                    "type": "number",
                    "description": "Selling price per unit (for break-even)",
                },
                "variable_cost_per_unit": {
                    "type": "number",
                    "description": "Variable cost per unit (for break-even)",
                },
            },
            "required": ["calculation_type"],
        },
    },
    {
        "name": "get_stock_info",
        "description": (
            "Get current price, market cap, P/E ratio, 52-week range, "
            "and recent performance for a stock ticker symbol."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "symbol": {
                    "type": "string",
                    "description": "Ticker symbol e.g. AAPL, GOOGL, MSFT, TSLA",
                },
                "period": {
                    "type": "string",
                    "enum": ["1d", "5d", "1mo", "3mo", "6mo", "1y"],
                    "description": "Look-back period (default 5d)",
                },
            },
            "required": ["symbol"],
        },
    },
]

# ─── TOOL IMPLEMENTATIONS ────────────────────────────────────────────────────


def tool_manage_tasks(inp: dict) -> str:
    tasks = st.session_state.tasks
    action = inp["action"]

    if action == "add":
        if not inp.get("title"):
            return "Error: 'title' is required."
        task = {
            "id": max((t["id"] for t in tasks), default=0) + 1,
            "title": inp["title"],
            "priority": inp.get("priority", "medium"),
            "due_date": inp.get("due_date"),
            "done": False,
            "created": datetime.now().strftime("%Y-%m-%d"),
        }
        tasks.append(task)
        due = f", due {task['due_date']}" if task["due_date"] else ""
        return f"Added task #{task['id']}: \"{task['title']}\" [{task['priority']}]{due}"

    if action == "list":
        if not tasks:
            return "Task list is empty. Add a task to get started!"
        lines = []
        for t in tasks:
            check = "✓" if t["done"] else "○"
            pri = {"high": "🔴", "medium": "🟡", "low": "🟢"}.get(t["priority"], "⚪")
            due = f"  (due {t['due_date']})" if t.get("due_date") else ""
            lines.append(f"{check} #{t['id']} {pri} {t['title']}{due}")
        pending = sum(1 for t in tasks if not t["done"])
        lines.append(f"\n{len(tasks)} total · {pending} pending")
        return "\n".join(lines)

    if action == "complete":
        tid = inp.get("task_id")
        for t in tasks:
            if t["id"] == tid:
                t["done"] = True
                return f"Task #{tid} \"{t['title']}\" marked complete ✓"
        return f"No task with ID {tid}."

    if action == "delete":
        tid = inp.get("task_id")
        for i, t in enumerate(tasks):
            if t["id"] == tid:
                tasks.pop(i)
                return f"Task #{tid} deleted."
        return f"No task with ID {tid}."

    return f"Unknown action: {action}"


def tool_manage_expenses(inp: dict) -> str:
    expenses = st.session_state.expenses
    action = inp["action"]

    if action == "add":
        if inp.get("amount") is None:
            return "Error: 'amount' is required."
        exp = {
            "id": max((e["id"] for e in expenses), default=0) + 1,
            "amount": round(float(inp["amount"]), 2),
            "category": inp.get("category", "other").lower(),
            "description": inp.get("description", ""),
            "date": inp.get("date", datetime.now().strftime("%Y-%m-%d")),
        }
        expenses.append(exp)
        desc = f" — {exp['description']}" if exp["description"] else ""
        return f"Logged #{exp['id']}: ${exp['amount']:.2f} [{exp['category']}]{desc}"

    if action == "list":
        if not expenses:
            return "No expenses recorded yet."
        lines = []
        for e in expenses:
            desc = f" — {e['description']}" if e.get("description") else ""
            lines.append(f"#{e['id']}: ${e['amount']:.2f} [{e['category']}] {e['date']}{desc}")
        total = sum(e["amount"] for e in expenses)
        lines.append(f"\nTotal: ${total:.2f} across {len(expenses)} expenses")
        return "\n".join(lines)

    if action == "summary":
        if not expenses:
            return "No expenses to summarize."
        by_cat: dict = {}
        for e in expenses:
            by_cat[e["category"]] = by_cat.get(e["category"], 0) + e["amount"]
        total = sum(by_cat.values())
        lines = [f"Expense Summary — ${total:.2f} total\n"]
        for cat, amt in sorted(by_cat.items(), key=lambda x: -x[1]):
            pct = amt / total * 100
            lines.append(f"  {cat.capitalize():<20} ${amt:>8.2f}   ({pct:.1f}%)")
        return "\n".join(lines)

    if action == "delete":
        eid = inp.get("expense_id")
        for i, e in enumerate(expenses):
            if e["id"] == eid:
                expenses.pop(i)
                return f"Expense #{eid} deleted."
        return f"No expense with ID {eid}."

    return f"Unknown action: {action}"


def tool_financial_calculator(inp: dict) -> str:
    calc = inp["calculation_type"]

    def fmt(n: float) -> str:
        return f"${n:,.2f}"

    try:
        if calc == "compound_interest":
            P = float(inp.get("principal", 0))
            r = float(inp.get("annual_rate", 0)) / 100
            t = float(inp.get("years", 1))
            n = int(inp.get("compounds_per_year", 12))
            A = P * (1 + r / n) ** (n * t)
            return (
                f"Compound Interest\n"
                f"  Principal:       {fmt(P)}\n"
                f"  Rate:            {inp.get('annual_rate')}% / year\n"
                f"  Compounding:     {n}× / year\n"
                f"  Term:            {t} years\n"
                f"  Final amount:    {fmt(A)}\n"
                f"  Interest earned: {fmt(A - P)}"
            )

        if calc == "loan_payment":
            P = float(inp.get("loan_amount", 0))
            r_monthly = float(inp.get("annual_rate", 0)) / 100 / 12
            n = int(float(inp.get("loan_term_years", 1)) * 12)
            pmt = (
                P * (r_monthly * (1 + r_monthly) ** n) / ((1 + r_monthly) ** n - 1)
                if r_monthly
                else P / n
            )
            total = pmt * n
            return (
                f"Loan Payment\n"
                f"  Loan amount:     {fmt(P)}\n"
                f"  Rate:            {inp.get('annual_rate')}% / year\n"
                f"  Term:            {inp.get('loan_term_years')} years ({n} months)\n"
                f"  Monthly payment: {fmt(pmt)}\n"
                f"  Total paid:      {fmt(total)}\n"
                f"  Total interest:  {fmt(total - P)}"
            )

        if calc == "roi":
            cost = float(inp.get("cost", 0))
            revenue = float(inp.get("revenue", 0))
            if cost == 0:
                return "Error: 'cost' must be non-zero."
            roi = (revenue - cost) / cost * 100
            return (
                f"Return on Investment\n"
                f"  Cost:       {fmt(cost)}\n"
                f"  Revenue:    {fmt(revenue)}\n"
                f"  Net profit: {fmt(revenue - cost)}\n"
                f"  ROI:        {roi:.2f}%"
            )

        if calc == "retirement_savings":
            current = float(inp.get("current_savings", 0))
            monthly = float(inp.get("monthly_contribution", 0))
            r = float(inp.get("annual_rate", 7)) / 100 / 12
            t_months = int(float(inp.get("years", 30)) * 12)
            fv_current = current * (1 + r) ** t_months
            fv_contrib = (
                monthly * ((1 + r) ** t_months - 1) / r if r else monthly * t_months
            )
            total = fv_current + fv_contrib
            contributed = current + monthly * t_months
            return (
                f"Retirement Projection\n"
                f"  Current savings:   {fmt(current)}\n"
                f"  Monthly contrib:   {fmt(monthly)}\n"
                f"  Annual return:     {inp.get('annual_rate', 7)}%\n"
                f"  Time horizon:      {inp.get('years', 30)} years\n"
                f"  Total deposited:   {fmt(contributed)}\n"
                f"  Investment growth: {fmt(total - contributed)}\n"
                f"  Final balance:     {fmt(total)}"
            )

        if calc == "break_even":
            fixed = float(inp.get("fixed_costs", 0))
            price = float(inp.get("price_per_unit", 0))
            var = float(inp.get("variable_cost_per_unit", 0))
            if price <= var:
                return "Error: price_per_unit must exceed variable_cost_per_unit."
            units = fixed / (price - var)
            return (
                f"Break-Even Analysis\n"
                f"  Fixed costs:        {fmt(fixed)}\n"
                f"  Price / unit:       {fmt(price)}\n"
                f"  Variable / unit:    {fmt(var)}\n"
                f"  Contribution margin:{fmt(price - var)}\n"
                f"  Break-even units:   {units:,.0f}\n"
                f"  Break-even revenue: {fmt(units * price)}"
            )

        return f"Unknown calculation_type: {calc}"

    except (ValueError, ZeroDivisionError) as e:
        return f"Calculation error: {e}"


def tool_get_stock_info(inp: dict) -> str:
    try:
        import yfinance as yf
    except ImportError:
        return "yfinance is not installed. Run: pip install yfinance"

    symbol = inp["symbol"].upper().strip()
    period = inp.get("period", "5d")

    try:
        ticker = yf.Ticker(symbol)
        hist = ticker.history(period=period)
        if hist.empty:
            return f"No data found for '{symbol}'. Please verify the ticker symbol."
        info = ticker.info
        price = hist["Close"].iloc[-1]
        start = hist["Close"].iloc[0]
        chg = price - start
        chg_pct = chg / start * 100 if start else 0

        lines = [f"{symbol}  —  {info.get('longName', symbol)}"]
        lines.append(f"  Price:          ${price:.2f}")
        lines.append(f"  {period} change:   {chg:+.2f} ({chg_pct:+.2f}%)")

        cap = info.get("marketCap")
        if cap:
            label = f"${cap/1e12:.2f}T" if cap >= 1e12 else f"${cap/1e9:.2f}B"
            lines.append(f"  Market cap:     {label}")

        pe = info.get("trailingPE")
        if pe:
            lines.append(f"  P/E ratio:      {pe:.2f}")

        dy = info.get("dividendYield")
        if dy:
            lines.append(f"  Dividend yield: {dy * 100:.2f}%")

        hi52 = info.get("fiftyTwoWeekHigh")
        lo52 = info.get("fiftyTwoWeekLow")
        if hi52 and lo52:
            lines.append(f"  52-week range:  ${lo52:.2f} – ${hi52:.2f}")

        return "\n".join(lines)

    except Exception as e:
        return f"Error fetching '{symbol}': {e}"


def execute_tool(name: str, tool_input: dict) -> str:
    dispatch = {
        "manage_tasks": tool_manage_tasks,
        "manage_expenses": tool_manage_expenses,
        "financial_calculator": tool_financial_calculator,
        "get_stock_info": tool_get_stock_info,
    }
    fn = dispatch.get(name)
    if fn is None:
        return f"Unknown tool: {name}"
    return fn(tool_input)


# ─── SYSTEM PROMPT ───────────────────────────────────────────────────────────

SYSTEM = """You are a smart productivity and finance assistant powered by Claude. Be concise, practical, and helpful.

PRODUCTIVITY SKILLS:
• Task management — use manage_tasks to add/list/complete/delete tasks
• Summarization — summarize documents, articles, or emails directly (no tool needed)
• Email drafting — write polished emails in any requested tone directly (no tool needed)
• Meeting notes — format raw notes into structured summaries with action items directly (no tool needed)

FINANCE SKILLS:
• Expense tracking — use manage_expenses to log and categorize spending
• Budget analysis — compare income vs. expenses; use the 50/30/20 rule as a baseline
• Financial calculations — use financial_calculator for compound interest, loans, ROI, retirement, break-even
• Stock data — use get_stock_info for current prices and market metrics

GUIDELINES:
- Use tools proactively when the request clearly needs one (e.g., "add a task", "log $50 for groceries")
- For text tasks (summaries, emails, meeting notes), produce the output directly — no tool needed
- Financial calculations require the financial_calculator tool; don't estimate them manually
- Format currency as $X,XXX.XX; percentages as X.XX%
- Keep financial advice factual; note it's informational, not professional advice
- For summaries, use clear structure (bullets, headers); for emails, include proper salutation and closing"""

# ─── CHAT FUNCTION ───────────────────────────────────────────────────────────


def send_message(user_text: str) -> str:
    """Send user message to Claude, run agentic loop, return final assistant text."""
    st.session_state.api_messages.append({"role": "user", "content": user_text})

    while True:
        resp = client.messages.create(
            model="claude-opus-4-6",
            max_tokens=4096,
            system=SYSTEM,
            tools=TOOLS,
            messages=st.session_state.api_messages,
        )

        if resp.stop_reason == "end_turn":
            st.session_state.api_messages.append(
                {"role": "assistant", "content": resp.content}
            )
            return next((b.text for b in resp.content if b.type == "text"), "")

        if resp.stop_reason == "tool_use":
            st.session_state.api_messages.append(
                {"role": "assistant", "content": resp.content}
            )
            results = []
            for block in resp.content:
                if block.type == "tool_use":
                    result = execute_tool(block.name, block.input)
                    results.append(
                        {
                            "type": "tool_result",
                            "tool_use_id": block.id,
                            "content": result,
                        }
                    )
            st.session_state.api_messages.append(
                {"role": "user", "content": results}
            )
        else:
            return next((b.text for b in resp.content if b.type == "text"), "")


# ─── UI ──────────────────────────────────────────────────────────────────────

st.title("🤖 Claude Productivity & Finance")
st.caption("Powered by claude-opus-4-6 · Tasks, expenses, calculations, stock data, emails & more")

# ── Sidebar ──────────────────────────────────────────────────────────────────
with st.sidebar:
    st.header("⚡ Quick Actions")

    quick_actions = {
        "📋 List my tasks": "Show me all my tasks",
        "💸 Expense summary": "Give me a summary of my expenses by category",
        "📈 Check AAPL stock": "Get current stock info for AAPL",
        "🧮 Mortgage payment": (
            "Calculate monthly payments on a $400,000 mortgage at 6.5% for 30 years"
        ),
        "💰 Retirement projection": (
            "Project retirement savings: $50,000 current balance, "
            "$500/month contribution, 7% return, 30 years"
        ),
    }

    for label, prompt in quick_actions.items():
        if st.button(label, use_container_width=True):
            st.session_state["_queued_prompt"] = prompt

    st.divider()

    with st.expander("📊 Stats", expanded=True):
        pending_tasks = sum(1 for t in st.session_state.tasks if not t["done"])
        st.metric(
            "Tasks",
            len(st.session_state.tasks),
            delta=f"{pending_tasks} pending" if st.session_state.tasks else None,
        )
        total_spent = sum(e["amount"] for e in st.session_state.expenses)
        st.metric(
            "Expenses tracked",
            f"${total_spent:,.2f}",
            delta=f"{len(st.session_state.expenses)} items" if st.session_state.expenses else None,
        )

    st.divider()
    st.caption("**Skills available:**")
    st.caption("✅ Task management")
    st.caption("💸 Expense tracking")
    st.caption("🧮 Financial calculations")
    st.caption("📈 Stock information")
    st.caption("📝 Document summaries")
    st.caption("✉️ Email drafting")
    st.caption("📋 Meeting notes")

    st.divider()
    if st.button("🗑️ Clear conversation", use_container_width=True):
        st.session_state.chat_history = []
        st.session_state.api_messages = []
        st.rerun()

# ── Chat history ─────────────────────────────────────────────────────────────
for msg in st.session_state.chat_history:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])

# ── Handle quick-action button clicks ────────────────────────────────────────
queued = st.session_state.get("_queued_prompt")
if queued:
    del st.session_state["_queued_prompt"]
    with st.chat_message("user"):
        st.markdown(queued)
    with st.chat_message("assistant"):
        with st.spinner("Working on it…"):
            reply = send_message(queued)
        st.markdown(reply)
    st.session_state.chat_history.append({"role": "user", "content": queued})
    st.session_state.chat_history.append({"role": "assistant", "content": reply})

# ── Chat input ───────────────────────────────────────────────────────────────
if prompt := st.chat_input("Ask about tasks, expenses, stock prices, financial calculations…"):
    with st.chat_message("user"):
        st.markdown(prompt)
    with st.chat_message("assistant"):
        with st.spinner("Working on it…"):
            reply = send_message(prompt)
        st.markdown(reply)
    st.session_state.chat_history.append({"role": "user", "content": prompt})
    st.session_state.chat_history.append({"role": "assistant", "content": reply})
