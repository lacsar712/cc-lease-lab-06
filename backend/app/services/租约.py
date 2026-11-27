from __future__ import annotations

import sqlite3
import uuid
from datetime import datetime, timedelta, timezone

from app.db import 连接
from app.services import 资源, 校验, 说明, 顺序


def _默认租期分钟() -> int:
    规 = 说明.租账规()
    try:
        return max(5, int(规.get("默认租期分钟", "120")))
    except ValueError:
        return 120


def _留痕(conn, 操作, 租约号="", 池键="", 详情=""):
    conn.execute(
        "INSERT INTO 操作留痕(时刻,操作,租约号,池键,详情) VALUES (?,?,?,?,?)",
        (校验.此刻(), 操作, 租约号, 池键, 详情),
    )


def 申领(body: dict) -> dict:
    池键 = 校验.池键(body.get("池键"))
    租户 = 校验.租户(body.get("租户"))
    租约号 = str(body.get("租约号") or f"ls-{uuid.uuid4().hex[:10]}")
    租约号 = 校验.租约号(租约号)
    分钟 = int(body.get("租期分钟") or _默认租期分钟())
    分钟 = 校验.正整数("租期分钟", 分钟, 下限=5, 上限=60 * 24 * 30)

    conn = 连接()
    try:
        if conn.execute("SELECT 1 FROM 租约 WHERE 租约号=?", (租约号,)).fetchone():
            raise ValueError("租约号已存在")
        资源.预占一格(池键)
        现在 = datetime.now(timezone.utc)
        到期 = 现在 + timedelta(minutes=分钟)
        iso = lambda dt: dt.strftime("%Y-%m-%dT%H:%M:%SZ")
        生效 = bool(body.get("立即生效", True))
        状态 = "生效中" if 生效 else "待生效"
        序号 = int(body.get("序号") or 0)
        conn.execute(
            """INSERT INTO 租约
               (租约号,池键,租户,状态,申领时,生效时,到期时刻,续约次数,更新时,序号,顺序判定,顺序键)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                租约号,
                池键,
                租户,
                状态,
                iso(现在),
                iso(现在) if 生效 else "",
                iso(到期),
                0,
                iso(现在),
                序号,
                "顺序合法" if 生效 and 序号 > 0 else "",
                "",
            ),
        )
        if 生效 and 序号 > 0:
            顺序.基线登记(conn, 租户, 序号)
        _留痕(conn, "申领租约", 租约号, 池键, 租户)
        conn.commit()
        return 说明.租约一条(租约号)
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def 激活(租约号: str, 顺序快照键: str | None = None) -> dict:
    租约号 = 校验.租约号(租约号)
    conn = 连接()
    try:
        row = conn.execute("SELECT * FROM 租约 WHERE 租约号=?", (租约号,)).fetchone()
        if not row:
            raise ValueError("无此租约")
        if row["状态"] != "待生效":
            raise ValueError("仅待生效租约可激活")
        租户 = str(row["租户"])
        序号 = int(row["序号"] or 0)

        # 顺序闸外的快照，进入写事务后作 CAS 复核。
        # 页面由“详情/列表”读得闸键后随激活带上；服务端只把它当作“读到的旧值”，
        # 事务内必须与当前闸键一致，不一致即争用，并记入拒回轨。
        if 顺序快照键 is None:
            快照键 = 顺序.取快照(租户)
        else:
            快照键 = str(顺序快照键)
        with 顺序.闸锁:
            try:
                # BEGIN IMMEDIATE 本身可能因跨会话持锁而超时；须转成顺序已拒，
                # 不能以数据库异常逃逸成 500。
                conn.execute("BEGIN IMMEDIATE")
            except sqlite3.OperationalError:
                raise ValueError("顺序已拒·争用：顺序闸被另一会话占用，请稍后重试")
            try:
                闸 = conn.execute(
                    "SELECT * FROM 顺序闸 WHERE 租户=?", (租户,)
                ).fetchone()
                已激活号 = int(闸["已激活号"]) if 闸 else 0
                当前键 = str(闸["顺序键"]) if 闸 else ""
                池键 = str(row["池键"])
                现在 = 校验.此刻()

                def _拒(类型: str, 说明文: str, 入影: bool = True) -> None:
                    顺序.记账拒回(
                        conn, 租约号, 租户, 序号, 已激活号, 类型, 说明文, 入影=入影
                    )
                    conn.execute(
                        "UPDATE 租约 SET 顺序判定='顺序已拒', 顺序键=?, 更新时=? WHERE 租约号=?",
                        (当前键, 现在, 租约号),
                    )
                    conn.commit()

                if 当前键 != 快照键:
                    # 争用不是乱序：只记拒回轨，不迁入乱序影子；租约仍可重试。
                    _拒(
                        "争用",
                        f"顺序键已被并发推进（快照 {快照键 or '空'} → {当前键 or '空'}），本次不入生效",
                        入影=False,
                    )
                    raise ValueError("顺序已拒·争用：顺序键已被他人推进，请刷新后重试")
                if 序号 <= 0:
                    if 已激活号 or 当前键:
                        # 租户已有顺序轨，未编号的待生效租约不得绕过闸口。
                        _拒("未编号", "待生效租约未登记顺序号，不得越过顺序闸激活")
                        raise ValueError("顺序已拒：待生效租约未登记顺序号")
                    # 无顺序轨的历史租约按历史放行：无号可回拨，记活面合法，不写通过轨。
                    conn.execute(
                        """UPDATE 租约 SET 状态='生效中', 生效时=?, 顺序判定='顺序合法', 更新时=?
                           WHERE 租约号=? AND 状态='待生效'""",
                        (现在, 现在, 租约号),
                    )
                    if conn.execute("SELECT changes()").fetchone()[0] != 1:
                        conn.rollback()
                        raise ValueError("租约状态已被他人推进，本次未写生效")
                    _留痕(conn, "激活租约", 租约号, 池键)
                    conn.commit()
                    conn.close()
                    回 = 说明.租约一条(租约号)
                    回["顺序状态"] = 顺序.顺序已通过
                    回["上一已激活号"] = 0
                    回["历史放行"] = True
                    return 回
                if 序号 <= 已激活号:
                    _拒("回拨", f"方号回拨：序号 {序号} 不高于已激活号 {已激活号}")
                    raise ValueError(
                        f"顺序已拒·回拨：序号 {序号} 已回拨于上一张已激活号 {已激活号}"
                    )
                if 序号 > 已激活号 + 1:
                    _拒("跳号", f"序号跳号：序号 {序号} 越过下一号 {已激活号 + 1}")
                    raise ValueError(
                        f"顺序已拒·跳号：序号 {序号} 越过下一张应激活号 {已激活号 + 1}"
                    )

                键 = 顺序.记账通过(conn, 租约号, 租户, 序号, 已激活号)
                conn.execute(
                    """UPDATE 租约
                       SET 状态='生效中', 生效时=?, 顺序判定='顺序合法', 顺序键=?, 更新时=?
                       WHERE 租约号=? AND 状态='待生效'""",
                    (现在, 键, 现在, 租约号),
                )
                if conn.execute("SELECT changes()").fetchone()[0] != 1:
                    conn.rollback()
                    raise ValueError("顺序已拒：租约状态已被他人推进，本次未写生效")
                _留痕(conn, "激活租约", 租约号, 池键)
                conn.commit()
            except Exception:
                conn.rollback()
                raise
        回 = 说明.租约一条(租约号)
        回["顺序状态"] = 顺序.顺序已通过
        回["上一已激活号"] = 已激活号
        return 回
    finally:
        conn.close()


def 标记回收(租约号: str) -> dict:
    租约号 = 校验.租约号(租约号)
    conn = 连接()
    try:
        row = conn.execute("SELECT * FROM 租约 WHERE 租约号=?", (租约号,)).fetchone()
        if not row:
            raise ValueError("无此租约")
        if row["状态"] == "已回收":
            return dict(row)
        池键 = row["池键"]
        conn.execute(
            "UPDATE 租约 SET 状态='已回收', 更新时=? WHERE 租约号=?",
            (校验.此刻(), 租约号),
        )
        资源.释放一格(池键)
        _留痕(conn, "租约已回收", 租约号, 池键)
        conn.commit()
        return 说明.租约一条(租约号)
    finally:
        conn.close()


def 扫描逾期() -> list:
    """将已过宽限的生效租约送入回收匣，返回处理列表。"""
    规 = 说明.租账规()
    try:
        宽限 = int(规.get("心跳宽限分钟", "15"))
    except ValueError:
        宽限 = 15
    conn = 连接()
    out = []
    try:
        rows = conn.execute(
            "SELECT * FROM 租约 WHERE 状态 IN ('生效中','已续约')"
        ).fetchall()
        for row in rows:
            if not 校验.是否到期(row["到期时刻"], 宽限):
                continue
            from app.services import 回收

            item = 回收.入匣(
                {
                    "租约号": row["租约号"],
                    "原因": "到期未续",
                }
            )
            标记回收(row["租约号"])
            out.append(item)
        return out
    finally:
        conn.close()