from .db import connect


def record(provider, model, prompt, completion, total):
    con = connect()
    try:
        con.execute(
            "INSERT INTO usage(provider, model, prompt_tokens, completion_tokens, total_tokens)"
            " VALUES (?,?,?,?,?)",
            (provider, model, int(prompt or 0), int(completion or 0), int(total or 0)),
        )
        con.commit()
    finally:
        con.close()


def summary(provider):
    con = connect()
    try:
        month = con.execute(
            "SELECT COALESCE(SUM(total_tokens),0) FROM usage WHERE provider=?"
            " AND strftime('%Y-%m', ts)=strftime('%Y-%m','now')", (provider,)).fetchone()[0]
        total = con.execute(
            "SELECT COALESCE(SUM(total_tokens),0) FROM usage WHERE provider=?",
            (provider,)).fetchone()[0]
        per_model = [dict(r) for r in con.execute(
            "SELECT model, SUM(total_tokens) AS tokens FROM usage WHERE provider=?"
            " GROUP BY model ORDER BY tokens DESC", (provider,))]
        return {"month": month, "total": total, "per_model": per_model}
    finally:
        con.close()
