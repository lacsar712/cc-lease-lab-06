"""测顺序闸丙：两名操作员同时激活相邻序号，双会话抢顺序锁，只许一侧生效。"""

import os
import tempfile
import threading
from pathlib import Path

_tmp = tempfile.mkdtemp()
os.environ["数据目录"] = _tmp
os.environ["夹具目录"] = str(Path(__file__).resolve().parents[2] / "fixtures")

import pytest

from app import seed, db
from app.services import 夹具, 顺序, 说明, 租约


def setup_module():
    d = Path(tempfile.mkdtemp())
    db.数据目录 = d
    db.库路径 = d / "租约台.db"
    seed.初始化库()


def test_丙_相邻号并发只一侧生效():
    夹具.批量申领("回拨序号")
    # 基准 2 已生效；两侧都在页面上读到同一份顺序键，再同时激活 3 与 4。
    快照 = 顺序.取快照("fixture-seq")
    assert 快照
    结果 = {}
    拦 = threading.Barrier(2)

    def 侧(号, 名):
        拦.wait()
        try:
            结果[名] = ("通过", 租约.激活(号, 顺序快照键=快照))
        except ValueError as e:
            结果[名] = ("拒回", str(e))

    t1 = threading.Thread(target=侧, args=("ls-seq-n3", "甲"))
    t2 = threading.Thread(target=侧, args=("ls-seq-n4", "乙"))
    t1.start()
    t2.start()
    t1.join()
    t2.join()

    # 一侧留下生效行，另一侧必须顺序已拒，不得双成功。
    通 = [k for k, v in 结果.items() if v[0] == "通过"]
    拒 = [k for k, v in 结果.items() if v[0] == "拒回"]
    assert len(通) == 1, 结果
    assert len(拒) == 1, 结果
    assert "顺序已拒" in [v[1] for v in 结果.values() if v[0] == "拒回"][0]

    # 通过轨与生效表各只一行相邻号。
    通轨 = 顺序.通过列表()
    相邻 = [x for x in 通轨 if x["租约号"] in ("ls-seq-n3", "ls-seq-n4")]
    assert len(相邻) == 1, 通轨
    生效行 = 说明.租约列表("生效中")
    相邻生效 = [x for x in 生效行 if x["租约号"] in ("ls-seq-n3", "ls-seq-n4")]
    assert len(相邻生效) == 1

    # 顺序键不被互相覆盖：闸口应等于通过轨末键。
    闸 = 顺序.闸行("fixture-seq")
    assert 闸["顺序键"] == 通轨[-1]["顺序键"]
    assert 闸["已激活号"] == 通轨[-1]["序号"]

    # 互证不得因争用而误标双合法。
    from app.services import 互证

    rep = 互证.跑一次()
    assert rep["影子误标合法"] == 0
