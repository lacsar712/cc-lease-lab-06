async function 刷新报告() {
  const rows = await 租约台.getJSON('/api/互证');
  const tb = document.getElementById('报告表');
  tb.innerHTML = '';
  for (const r of rows) {
    const tr = document.createElement('tr');
    tr.innerHTML =
      '<td>' + 租约台.安全文本(r.报告号) + '</td>' +
      '<td>' + 租约台.安全文本(租约台.格式化时刻(r.时刻)) + '</td>' +
      '<td>' + 租约台.安全文本(r.结论) + '</td>' +
      '<td>' + (r.是否对齐 ? '对齐' : '有差异') + '</td>' +
      '<td>' + 租约台.安全文本(r.差异摘要) + '</td>';
    tb.appendChild(tr);
  }
}

async function 刷新留痕() {
  const rows = await 租约台.getJSON('/api/留痕');
  const tb = document.getElementById('留痕表');
  tb.innerHTML = '';
  for (const r of rows.slice(0, 30)) {
    const tr = document.createElement('tr');
    tr.innerHTML =
      '<td>' + 租约台.安全文本(租约台.格式化时刻(r.时刻)) + '</td>' +
      '<td>' + 租约台.安全文本(r.操作) + '</td>' +
      '<td>' + 租约台.安全文本(r.租约号) + '</td>' +
      '<td>' + 租约台.安全文本(r.详情) + '</td>';
    tb.appendChild(tr);
  }
}

async function 刷新顺序视图() {
  const 路径 = document.getElementById('读路径').value;
  const 读 = await 租约台.getJSON('/api/顺序/读页?路径=' + encodeURIComponent(路径));
  const 页表 = document.getElementById('读页表');
  页表.innerHTML = '';
  const tr = document.createElement('tr');
  tr.innerHTML =
    '<td>' + 租约台.安全文本(读.路径) + '</td>' +
    '<td>' + 租约台.安全文本(读.条数) + '</td>' +
    '<td>' + (读.失败 ? '失败' : '成功') + '</td>';
  页表.appendChild(tr);

  const 闸 = await 租约台.getJSON('/api/顺序/闸');
  const 闸表 = document.getElementById('闸表');
  闸表.innerHTML = '';
  for (const g of 闸) {
    const r = document.createElement('tr');
    r.innerHTML =
      '<td>' + 租约台.安全文本(g.租户) + '</td>' +
      '<td>' + 租约台.安全文本(g.已激活号) + '</td>' +
      '<td>' + 租约台.安全文本(g.顺序键) + '</td>';
    闸表.appendChild(r);
  }

  const 拒 = await 租约台.getJSON('/api/顺序/拒回');
  const 拒表 = document.getElementById('拒回表');
  拒表.innerHTML = '';
  for (const x of 拒) {
    const r = document.createElement('tr');
    r.innerHTML =
      '<td>' + 租约台.安全文本(x.租约号) + '</td>' +
      '<td>' + 租约台.安全文本(x.租户) + '</td>' +
      '<td>' + 租约台.安全文本(x.序号) + '</td>' +
      '<td>' + 租约台.安全文本(x.上一已激活号) + '</td>' +
      '<td>' + 租约台.安全文本(x.判定) + '</td>' +
      '<td>' + 租约台.安全文本(x.原因) + '</td>';
    拒表.appendChild(r);
  }

  const 影 = await 租约台.getJSON('/api/顺序/影子');
  const 影表 = document.getElementById('影子表');
  影表.innerHTML = '';
  for (const x of 影) {
    const r = document.createElement('tr');
    const 误标 = x.顺序判定 === '顺序合法';
    r.innerHTML =
      '<td>' + 租约台.安全文本(x.租约号) + '</td>' +
      '<td>' + 租约台.安全文本(x.租户) + '</td>' +
      '<td>' + 租约台.安全文本(x.序号) + '</td>' +
      '<td>' + (误标 ? '<span class="徽章 已回收">误标合法</span>' : 租约台.安全文本(x.顺序判定)) + '</td>' +
      '<td>' + 租约台.安全文本(x.可读集合) + '</td>' +
      '<td>' + 租约台.安全文本(x.原因) + '</td>';
    影表.appendChild(r);
  }
}

document.getElementById('刷顺序钮').onclick = () => 刷新顺序视图();
document.getElementById('读路径').onchange = () => 刷新顺序视图();

document.getElementById('跑互证').onclick = async () => {
  const rep = await 租约台.postJSON('/api/互证/跑', {});
  document.getElementById('互证详情').textContent = JSON.stringify(rep, null, 2);
  await 刷新报告();
  await 刷新留痕();
  await 刷新顺序视图();
};

刷新报告();
刷新留痕();
刷新顺序视图();
