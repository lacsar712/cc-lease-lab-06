from __future__ import annotations

from app.db import 连接
from app.services import 校验, 说明, 顺序


def 跑一次() -> dict:
    conn = 连接()
    try:
        租约总数 = conn.execute("SELECT COUNT(*) FROM 租约").fetchone()[0]
        生效 = conn.execute(
            "SELECT COUNT(*) FROM 租约 WHERE 状态 IN ('生效中','已续约')"
        ).fetchone()[0]
        待回收 = conn.execute("SELECT COUNT(*) FROM 回收匣 WHERE 状态='待回收'").fetchone()[0]
        池已占合计 = conn.execute("SELECT COALESCE(SUM(已占),0) FROM 资源池").fetchone()[0]
        占用按租约 = conn.execute(
            "SELECT COUNT(*) FROM 租约 WHERE 状态 IN ('生效中','已续约','待生效')"
        ).fetchone()[0]
        差异 = []
        if int(池已占合计) != int(占用按租约):
            差异.append(f"池已占合计 {池已占合计} 与未回收租约数 {占用按租约} 不一致")
        禁用池租约 = conn.execute(
            """SELECT l.租约号 FROM 租约 l JOIN 资源池 p ON l.池键=p.池键
               WHERE p.启用=0 AND l.状态 IN ('生效中','已续约')"""
        ).fetchall()
        if 禁用池租约:
            差异.append(
                "禁用池仍有生效租约: " + ",".join(r["租约号"] for r in 禁用池租约)
            )
        待生效过期 = conn.execute(
            """SELECT 租约号 FROM 租约 WHERE 状态='待生效'
               AND 到期时刻 < datetime('now')"""
        ).fetchall()
        if 待生效过期:
            差异.append("待生效但已过期: " + ",".join(r["租约号"] for r in 待生效过期))

        # 顺序同核：回拨列表、详情序号与设置闸口必须同核；影子不得误标合法。
        影子误标合法 = conn.execute(
            "SELECT COUNT(*) FROM 乱序影子 WHERE 顺序判定='顺序合法'"
        ).fetchone()[0]
        if 影子误标合法:
            差异.append(f"乱序影子误标顺序合法 {影子误标合法} 条")
        回拨未留痕 = conn.execute(
            """SELECT r.租约号 FROM 顺序拒回轨 r
               LEFT JOIN 乱序影子 s ON s.租约号=r.租约号 AND s.序号=r.序号
               WHERE r.判定 LIKE '%回拨%' AND r.判定 NOT LIKE '%争用%'
                 AND s.编号 IS NULL"""
        ).fetchall()
        if 回拨未留痕:
            差异.append("回拨拒回未入乱序影子: " + ",".join(r["租约号"] for r in 回拨未留痕))
        闸不符 = conn.execute(
            """SELECT g.租户 FROM 顺序闸 g
               WHERE g.已激活号 <> (
                 SELECT COALESCE(MAX(序号),0) FROM 顺序通过轨 t WHERE t.租户=g.租户
               )
               AND g.已激活号 <> (
                 SELECT COALESCE(MAX(序号),0) FROM 租约 l
                 WHERE l.租户=g.租户 AND l.状态 IN ('生效中','已续约')
               )"""
        ).fetchall()
        if 闸不符:
            差异.append(
                "闸口与通过轨序号不同核: " + ",".join(r["租户"] for r in 闸不符 if r["租户"])
            )
        # 乱序拒回（回拨/跳号）的号永远不应落在生效集合；争用被拒后重试成功不算。
        回拨生效 = conn.execute(
            """SELECT 租约.租约号 FROM 租约
               WHERE 状态 IN ('生效中','已续约')
                 AND EXISTS (SELECT 1 FROM 顺序拒回轨 r
                             WHERE r.租约号=租约.租约号
                               AND (r.判定 LIKE '%回拨%' OR r.判定 LIKE '%跳号%'))"""
        ).fetchall()
        if 回拨生效:
            差异.append("拒回号仍写在生效集合: " + ",".join(r["租约号"] for r in 回拨生效))
        拒回序号失真 = conn.execute(
            """SELECT 租约.租约号 FROM 租约
               WHERE 状态 IN ('生效中','已续约') AND 序号 > 0
                 AND 顺序判定 <> '顺序合法'"""
        ).fetchall()
        if 拒回序号失真:
            差异.append("生效中但顺序判定非合法: " + ",".join(r["租约号"] for r in 拒回序号失真))
        顺序同核 = not (
            影子误标合法 or 回拨未留痕 or 闸不符 or 回拨生效 or 拒回序号失真
        )
        对齐 = len(差异) == 0
        结论 = "租账互证通过" if 对齐 else "租账互证发现差异"
        摘要 = "；".join(差异) if 差异 else "资源池占用与租约台账一致"
        时刻 = 校验.此刻()
        conn.execute(
            """INSERT INTO 互证报告(时刻,结论,差异摘要,租约总数,生效中数,待回收数,池已占合计,是否对齐)
               VALUES (?,?,?,?,?,?,?,?)""",
            (时刻, 结论, 摘要, 租约总数, 生效, 待回收, 池已占合计, 1 if 对齐 else 0),
        )
        报告号 = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
        conn.execute(
            "INSERT INTO 操作留痕(时刻,操作,详情) VALUES (?,?,?)",
            (时刻, "跑租账互证", 摘要),
        )
        conn.commit()
        明细 = {
            "报告号": 报告号,
            "时刻": 时刻,
            "结论": 结论,
            "差异摘要": 摘要,
            "差异": 差异,
            "是否全部对齐": 对齐,
            "影子误标合法": 影子误标合法,
            "顺序同核": 顺序同核,
            "租约总数": 租约总数,
            "生效中数": 生效,
            "待回收数": 待回收,
            "池已占合计": 池已占合计,
            "按租约计占用": 占用按租约,
        }
        return 明细
    finally:
        conn.close()