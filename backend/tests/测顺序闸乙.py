"""测顺序闸乙：互证不得把乱序影子误标顺序合法；活面只读顺序合法集合。"""

import os
import tempfile
from pathlib import Path

_tmp = tempfile.mkdtemp()
os.environ["数据目录"] = _tmp
os.environ["夹具目录"] = str(Path(__file__).resolve().parents[2] / "fixtures")

import pytest

from app import seed, db
from app.services import 夹具, 互证, 说明, 租约


def setup_module():
    d = Path(tempfile.mkdtemp())
    db.数据目录 = d
    db.库路径 = d / "租约台.db"
    seed.初始化库()


def test_乙_影子不得误标合法_读集合分叉():
    夹具.批量申领("回拨序号")
    # 先造一条回拨影子，但还没写通过轨。
    try:
        租约.激活("ls-seq-r1")
    except ValueError:
        pass

    from app.services import 顺序

    影 = 顺序.影子列表()
    assert any(x["租约号"] == "ls-seq-r1" for x in 影)
    assert all(x["顺序判定"] != "顺序合法" for x in 影)
    assert all(x["可读集合"] == "冷档" for x in 影)

    # 活面生效集合只应读顺序合法集合。
    活 = 顺序.活面生效列表()
    assert all(x["顺序判定"] == "顺序合法" for x in 活)
    assert not any(x["租约号"] == "ls-seq-r1" for x in 活)

    # 跑互证，不得把乱序影子标成合法；顺序同核须通过。
    rep = 互证.跑一次()
    assert rep["影子误标合法"] == 0
    assert rep["顺序同核"] is True
    assert not any("乱序影子误标" in d for d in rep["差异"])
    # 读口双写活页与冷档两套，均留在体内可见。
    页 = 顺序.读页合计()
    assert 页["活页"] >= 1
    assert 页["冷档"] >= 1

    # 通过一号后再核，闸口与设置闸同核。
    租约.激活("ls-seq-n3")
    闸 = 顺序.闸行("fixture-seq")
    assert 闸["已激活号"] == 3
    assert 闸["顺序键"]


def test_乙_甲路径乙路径各看各的():
    """甲路径（活面）不得看到拒回影子；乙路径（冷档）不得出现顺序合法。"""
    from app.services import 顺序

    甲 = 顺序.读路径("活面")
    乙 = 顺序.读路径("冷档")
    assert all(x["顺序判定"] == "顺序合法" for x in 甲["集合"])
    assert any(x["租约号"] == "ls-seq-r1" for x in 乙["集合"])
    assert all(x["顺序判定"] != "顺序合法" for x in 乙["集合"])
