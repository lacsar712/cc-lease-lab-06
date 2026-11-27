"""测顺序闸甲：回拨序号不得激活；跳号不得写成生效中；顺延方可写顺序已通过。"""

import os
import tempfile
from pathlib import Path

_tmp = tempfile.mkdtemp()
os.environ["数据目录"] = _tmp
os.environ["夹具目录"] = str(Path(__file__).resolve().parents[2] / "fixtures")

import pytest

from app import seed, db
from app.services import 夹具, 说明, 租约, 顺序


def setup_module():
    d = Path(tempfile.mkdtemp())
    db.数据目录 = d
    db.库路径 = d / "租约台.db"
    seed.初始化库()
    夹具.批量申领("回拨序号")


def _行(租约号):
    return 说明.租约一条(租约号)


def test_甲_回拨拒回_跳号拒回_顺延通过():
    # 基准已激活号为 2（夹具 ls-seq-b2 立即生效，序号 2）。
    # 甲分支：回拨序号 1 若仍激活成功，此断言先红。
    with pytest.raises(ValueError) as 回拨错:
        租约.激活("ls-seq-r1")
    assert "顺序已拒" in str(回拨错.value)
    assert "回拨" in str(回拨错.value)
    assert _行("ls-seq-r1")["状态"] == "待生效"
    assert str(_行("ls-seq-r1")["顺序判定"]).startswith("顺序已拒")

    # 跳号：序号 5 越过下一号，不得写成生效中。
    with pytest.raises(ValueError) as 跳号错:
        租约.激活("ls-seq-j5")
    assert "顺序已拒" in str(跳号错.value)
    assert "跳号" in str(跳号错.value)
    assert _行("ls-seq-j5")["状态"] == "待生效"

    # 顺延：3、4 依次通过，页面字段写顺序已通过。
    out3 = 租约.激活("ls-seq-n3")
    assert out3["顺序状态"] == "顺序已通过"
    assert out3["状态"] == "生效中"
    out4 = 租约.激活("ls-seq-n4")
    assert out4["顺序状态"] == "顺序已通过"
    assert out4["状态"] == "生效中"

    终 = _行("ls-seq-n4")
    assert 终["序号"] == 4
    assert 终["顺序判定"] == "顺序合法"

    # 回拨流水与通过轨分册记账，不并成一处。
    拒 = 顺序.拒回列表()
    assert any(x["租约号"] == "ls-seq-r1" and "回拨" in x["原因"] for x in 拒)
    assert any(x["租约号"] == "ls-seq-j5" and "跳号" in x["原因"] for x in 拒)
    通 = 顺序.通过列表()
    assert [x["租约号"] for x in 通] == ["ls-seq-n3", "ls-seq-n4"]
    assert not any(x["租约号"] in ("ls-seq-r1", "ls-seq-j5") for x in 通)

    # 闸口与通过轨顺序键同核，键只前进、不被回拨覆盖。
    闸 = 顺序.闸行("fixture-seq")
    assert 闸["已激活号"] == 4
    assert 闸["顺序键"] == 通[-1]["顺序键"]

    # 乱序影子只读归档，回拨租约仍在待生效。
    影 = 顺序.影子列表()
    assert any(x["租约号"] == "ls-seq-r1" for x in 影)
    assert all("合法" not in str(x["顺序判定"]) for x in 影)

    # 留痕可见顺序已拒。
    conn = db.连接()
    try:
        留 = conn.execute(
            "SELECT 操作,详情 FROM 操作留痕 WHERE 租约号='ls-seq-r1'"
        ).fetchall()
        assert any("顺序已拒" in str(r["操作"]) + str(r["详情"]) for r in 留)
    finally:
        conn.close()
