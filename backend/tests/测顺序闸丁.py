"""测顺序闸丁：争用不是乱序——只记拒回轨、不入冷档影子；拒后重试可顺序通过。"""

import os
import tempfile
from pathlib import Path

_tmp = tempfile.mkdtemp()
os.environ["数据目录"] = _tmp
os.environ["夹具目录"] = str(Path(__file__).resolve().parents[2] / "fixtures")

import pytest

from app import seed, db
from app.services import 夹具, 互证, 顺序, 租约


def setup_module():
    d = Path(tempfile.mkdtemp())
    db.数据目录 = d
    db.库路径 = d / "租约台.db"
    seed.初始化库()
    夹具.批量申领("回拨序号")


def test_丁_争用不入影_拒后重试可过():
    快照 = 顺序.取快照("fixture-seq")
    # 先推进闸键，让 4 号拿旧快照提交。
    租约.激活("ls-seq-n3")
    with pytest.raises(ValueError) as 错:
        租约.激活("ls-seq-n4", 顺序快照键=快照)
    assert "争用" in str(错.value)

    # 争用只入拒回轨，不得迁入乱序影子。
    拒 = 顺序.拒回列表()
    assert any(x["租约号"] == "ls-seq-n4" and "争用" in x["判定"] for x in 拒)
    影 = 顺序.影子列表()
    assert not any(x["租约号"] == "ls-seq-n4" for x in 影)
    assert not any("争用" in str(x["顺序判定"]) for x in 影)
    # 争用后租约仍待生效，可重试。
    assert 说明状态("ls-seq-n4") == "待生效"

    # 重试（带新快照）应顺序通过，且互证不得把它误报成拒回号仍生效。
    新快照 = 顺序.取快照("fixture-seq")
    out = 租约.激活("ls-seq-n4", 顺序快照键=新快照)
    assert out["顺序状态"] == "顺序已通过"
    rep = 互证.跑一次()
    assert rep["顺序同核"] is True, rep["差异"]


def 说明状态(号):
    from app.services import 说明

    return 说明.租约一条(号)["状态"]
