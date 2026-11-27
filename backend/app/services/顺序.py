"""顺序闸：待生效租约激活的顺序裁决、双轨记账与读集合分叉。

形态裁定（回拨命运双轨制）：
- 顺序键 CAS：调用方先在闸外取“顺序键快照”，进入写事务（BEGIN IMMEDIATE）后
  复核该键；键被并发推进即判“争用”，保证相邻序号并发激活只留一行生效。
- 命运双写分册：通过写“顺序通过轨”，拒回写“顺序拒回轨”，两轨不并表。
- 乱序影子迁入只读归档：回拨／跳号的尝试只落“乱序影子”（可读集合=冷档），
  永不写生效集合；争用只记拒回轨，不入影。
- 读集合分叉：甲路径读活面（仅顺序合法的生效集合），乙路径读冷档影子；
  每次读取的成败同时写入“顺序活页”与“顺序冷档”。
"""

from __future__ import annotations

import threading
import uuid

from app.db import 连接
from app.services import 校验

# 同进程内串联激活事务；跨进程由 BEGIN IMMEDIATE 的文件锁兜底。
闸锁 = threading.Lock()

顺序合法 = "顺序合法"
顺序已拒 = "顺序已拒"
顺序已通过 = "顺序已通过"


def 取快照(租户: str) -> str:
    """闸外的顺序键快照；激活时须原样带回，供事务内 CAS 复核。"""
    return 读闸键(租户)


def 读闸键(租户: str) -> str:
    conn = 连接()
    try:
        row = conn.execute("SELECT 顺序键 FROM 顺序闸 WHERE 租户=?", (租户,)).fetchone()
        return str(row["顺序键"]) if row else ""
    finally:
        conn.close()


def 闸行(租户: str) -> dict:
    conn = 连接()
    try:
        row = conn.execute("SELECT * FROM 顺序闸 WHERE 租户=?", (租户,)).fetchone()
        if row:
            return dict(row)
        return {"租户": 租户, "已激活号": 0, "顺序键": "", "更新时": ""}
    finally:
        conn.close()


def 闸列表() -> list:
    conn = 连接()
    try:
        return [dict(r) for r in conn.execute("SELECT * FROM 顺序闸 ORDER BY 租户").fetchall()]
    finally:
        conn.close()


def _新键(租户: str, 序号: int, 前缀: str = "") -> str:
    return f"{前缀}{租户}:{int(序号):06d}:{uuid.uuid4().hex[:10]}"


def 基线登记(conn, 租户: str, 序号: int) -> str:
    """立即生效的顺序租约登记为闸口基线，不写通过轨（非闸口放行）。"""
    键 = _新键(租户, 序号, 前缀="基线:")
    conn.execute(
        """INSERT INTO 顺序闸(租户,已激活号,顺序键,更新时) VALUES (?,?,?,?)
           ON CONFLICT(租户) DO UPDATE SET
             已激活号=MAX(顺序闸.已激活号, excluded.已激活号),
             顺序键=CASE WHEN excluded.已激活号 >= 顺序闸.已激活号
                         THEN excluded.顺序键 ELSE 顺序闸.顺序键 END,
             更新时=excluded.更新时""",
        (租户, int(序号), 键, 校验.此刻()),
    )
    return 键


def 记账通过(conn, 租约号: str, 租户: str, 序号: int, 上一已激活号: int) -> str:
    """写通过轨并推进闸键；返回本次顺序键。"""
    键 = _新键(租户, 序号)
    conn.execute(
        """INSERT INTO 顺序通过轨
           (顺序键,时刻,租约号,租户,序号,上一已激活号,顺序判定,状态)
           VALUES (?,?,?,?,?,?,?,?)""",
        (键, 校验.此刻(), 租约号, 租户, int(序号), int(上一已激活号), 顺序合法, 顺序已通过),
    )
    conn.execute(
        """INSERT INTO 顺序闸(租户,已激活号,顺序键,更新时) VALUES (?,?,?,?)
           ON CONFLICT(租户) DO UPDATE SET
             已激活号=excluded.已激活号, 顺序键=excluded.顺序键, 更新时=excluded.更新时""",
        (租户, int(序号), 键, 校验.此刻()),
    )
    return 键


def 记账拒回(
    conn,
    租约号: str,
    租户: str,
    序号: int,
    上一已激活号: int,
    类型: str,
    原因: str,
    入影: bool = True,
) -> None:
    判定 = f"{类型}乱序"
    conn.execute(
        """INSERT INTO 顺序拒回轨
           (时刻,租约号,租户,序号,上一已激活号,原因,状态,判定)
           VALUES (?,?,?,?,?,?,?,?)""",
        (校验.此刻(), 租约号, 租户, int(序号), int(上一已激活号), 原因, 顺序已拒, 判定),
    )
    if 入影:
        conn.execute(
            """INSERT INTO 乱序影子
               (时刻,租约号,租户,序号,顺序判定,可读集合,原因)
               VALUES (?,?,?,?,?,?,?)""",
            (校验.此刻(), 租约号, 租户, int(序号), 判定, "冷档", 原因),
        )
    conn.execute(
        "INSERT INTO 操作留痕(时刻,操作,租约号,详情) VALUES (?,?,?,?)",
        (校验.此刻(), "顺序已拒激活", 租约号, 原因),
    )


def 通过列表() -> list:
    conn = 连接()
    try:
        return [dict(r) for r in conn.execute("SELECT * FROM 顺序通过轨 ORDER BY 编号").fetchall()]
    finally:
        conn.close()


def 拒回列表() -> list:
    conn = 连接()
    try:
        return [dict(r) for r in conn.execute("SELECT * FROM 顺序拒回轨 ORDER BY 编号").fetchall()]
    finally:
        conn.close()


def 影子列表() -> list:
    conn = 连接()
    try:
        return [dict(r) for r in conn.execute("SELECT * FROM 乱序影子 ORDER BY 编号").fetchall()]
    finally:
        conn.close()


def 活面生效列表() -> list:
    """甲路径：只读顺序合法的生效集合，读结果双写活页与冷档两套。"""
    conn = 连接()
    try:
        rows = conn.execute(
            """SELECT 租约号,租户,池键,状态,序号,顺序判定,顺序键 FROM 租约
               WHERE 状态 IN ('生效中','已续约') AND 顺序判定='顺序合法'
                 AND NOT EXISTS (SELECT 1 FROM 乱序影子 m WHERE m.租约号=租约.租约号)
               ORDER BY 序号, 租约号"""
        ).fetchall()
        集合 = []
        for r in rows:
            d = dict(r)
            d["可读集合"] = "活面"
            集合.append(d)
        _记账读(conn, "活面", "成功" if 集合 else "失败", len(集合))
        conn.commit()
        return 集合
    finally:
        conn.close()


def 读路径(路径: str) -> dict:
    """读集合分叉：甲路径活面、乙路径冷档，各看各的。"""
    if 路径 == "活面":
        集合 = 活面生效列表()
        失败 = 0 if all(x["顺序判定"] == 顺序合法 for x in 集合) else 1
        return {"路径": "活面", "集合": 集合, "条数": len(集合), "失败": 失败}
    if 路径 == "冷档":
        conn = 连接()
        try:
            rows = [dict(r) for r in conn.execute("SELECT * FROM 乱序影子 ORDER BY 编号").fetchall()]
            _记账读(conn, "冷档", "成功", len(rows))
            conn.commit()
            return {"路径": "冷档", "集合": rows, "条数": len(rows), "失败": 0}
        finally:
            conn.close()
    raise ValueError("读路径仅支持 活面 或 冷档")


def _记账读(conn, 路径: str, 结果: str, 条数: int) -> None:
    for 表 in ("顺序活页", "顺序冷档"):
        conn.execute(
            f"INSERT INTO {表}(时刻,读路径,读结果,条数) VALUES (?,?,?,?)",
            (校验.此刻(), 路径, 结果, int(条数)),
        )


def 读页列表() -> dict:
    conn = 连接()
    try:
        return {
            "活页": [dict(r) for r in conn.execute(
                "SELECT * FROM 顺序活页 ORDER BY 编号 DESC LIMIT 40").fetchall()],
            "冷档": [dict(r) for r in conn.execute(
                "SELECT * FROM 顺序冷档 ORDER BY 编号 DESC LIMIT 40").fetchall()],
        }
    finally:
        conn.close()


def 读页合计() -> dict:
    conn = 连接()
    try:
        return {
            "活页": conn.execute("SELECT COUNT(*) FROM 顺序活页").fetchone()[0],
            "冷档": conn.execute("SELECT COUNT(*) FROM 顺序冷档").fetchone()[0],
        }
    finally:
        conn.close()


def 影子误标合法数() -> int:
    conn = 连接()
    try:
        return conn.execute(
            "SELECT COUNT(*) FROM 乱序影子 WHERE 顺序判定='顺序合法'"
        ).fetchone()[0]
    finally:
        conn.close()
