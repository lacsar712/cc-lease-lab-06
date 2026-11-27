"""测顺序闸戊：争用被拒后重试成活的号算顺序合法，必须进甲路径活面；
只有回拨/跳号这类乱序影子才被活面排除。"""

import os
import tempfile
from pathlib import Path

_tmp = tempfile.mkdtemp()
os.environ["数据目录"] = _tmp
os.environ["夹具目录"] = str(Path(__file__).resolve().parents[2] / "fixtures")

import pytest

from app import seed, db
from app.services import 夹具, 顺序, 租约


def setup_module():
    d = Path(tempfile.mkdtemp())
    db.数据目录 = d
    db.库路径 = d / "租约台.db"
    seed.初始化库()
    夹具.批量申领("回拨序号")


def test_戊_争用后成功仍读活面_乱序才出活面():
    快照 = 顺序.取快照("fixture-seq")
    # 3 号先占，4 号拿旧快照被争用拒。
    租约.激活("ls-seq-n3")
    with pytest.raises(ValueError):
        租约.激活("ls-seq-n4", 顺序快照键=快照)
    # 回拨号入乱序影子。
    with pytest.raises(ValueError):
        租约.激活("ls-seq-r1")
    # 4 号重试通过。
    租约.激活("ls-seq-n4")

    活 = 顺序.活面生效列表()
    号集 = {x["租约号"] for x in 活}
    assert "ls-seq-n3" in 号集
    # 争用后被拒但最终生效的号必须可见于甲路径。
    assert "ls-seq-n4" in 号集, 号集
    # 回拨号永不出现在活面。
    assert "ls-seq-r1" not in 号集
    assert all(x["顺序判定"] == "顺序合法" for x in 活)

    乙 = 顺序.读路径("冷档")
    assert any(x["租约号"] == "ls-seq-r1" for x in 乙["集合"])
    assert not any(x["租约号"] == "ls-seq-n4" for x in 乙["集合"])
