async function 填池下拉(sel) {
  const rows = await 租约台.getJSON('/api/资源池');
  sel.innerHTML = '';
  for (const r of rows) {
    if (!r.启用) continue;
    const o = document.createElement('option');
    o.value = r.池键;
    o.textContent = r.名称 + ' (' + r.池键 + ')';
    sel.appendChild(o);
  }
}

// 页面读到的顺序闸键快照；激活时原样带回，服务端事务内 CAS 复核。
let 闸快照 = {};

async function 刷新闸快照() {
  const 闸 = await 租约台.getJSON('/api/顺序/闸');
  闸快照 = {};
  for (const g of 闸) 闸快照[g.租户] = g.顺序键;
}

function 顺序判定文案(判定) {
  if (!判定) return '—';
  return 判定;
}

async function 刷新租约() {
  const st = document.getElementById('状态筛').value;
  const url = st ? '/api/租约?状态=' + encodeURIComponent(st) : '/api/租约';
  const rows = await 租约台.getJSON(url);
  const tb = document.getElementById('租约表');
  tb.innerHTML = '';
  for (const r of rows) {
    const tr = document.createElement('tr');
    const act = r.状态 === '待生效'
      ? '<button class="按钮" data-id="' + 租约台.安全文本(r.租约号) + '" data-tenant="' + 租约台.安全文本(r.租户) + '">激活</button>'
      : '';
    tr.innerHTML =
      '<td>' + 租约台.安全文本(r.租约号) + '</td>' +
      '<td>' + 租约台.安全文本(r.租户) + '</td>' +
      '<td>' + 租约台.安全文本(r.池键) + '</td>' +
      '<td>' + 租约台.安全文本(r.序号) + '</td>' +
      '<td>' + 租约台.状态徽章(r.状态) + '</td>' +
      '<td>' + 租约台.安全文本(顺序判定文案(r.顺序判定)) + '</td>' +
      '<td>' + 租约台.安全文本(租约台.格式化时刻(r.到期时刻)) + '</td>' +
      '<td>' + act + '</td>';
    tb.appendChild(tr);
  }
  tb.querySelectorAll('button').forEach((b) => {
    b.onclick = async () => {
      const msg = document.getElementById('申领消息');
      try {
        const rep = await 租约台.postJSON('/api/租约/激活', {
          租约号: b.dataset.id,
          顺序快照键: 闸快照[b.dataset.tenant] || '',
        });
        msg.textContent = rep.租约号 + ' ' + (rep.顺序状态 || '') +
          (rep.上一已激活号 != null ? '（上一已激活号 ' + rep.上一已激活号 + '）' : '');
      } catch (e) {
        msg.textContent = e.message;
      }
      await 刷新全部();
    };
  });
}

async function 刷新顺序() {
  const 闸 = await 租约台.getJSON('/api/顺序/闸');
  const tb = document.getElementById('顺序闸表');
  tb.innerHTML = '';
  for (const g of 闸) {
    const tr = document.createElement('tr');
    tr.innerHTML =
      '<td>' + 租约台.安全文本(g.租户) + '</td>' +
      '<td>' + 租约台.安全文本(g.已激活号) + '</td>' +
      '<td>' + 租约台.安全文本(g.顺序键) + '</td>' +
      '<td>' + 租约台.安全文本(租约台.格式化时刻(g.更新时)) + '</td>';
    tb.appendChild(tr);
  }
  const 通 = await 租约台.getJSON('/api/顺序/通过');
  const 拒 = await 租约台.getJSON('/api/顺序/拒回');
  const 轨 = document.getElementById('顺序轨表');
  轨.innerHTML = '';
  for (const x of 通) {
    const tr = document.createElement('tr');
    tr.innerHTML =
      '<td>通过轨</td>' +
      '<td>' + 租约台.安全文本(x.租约号) + '</td>' +
      '<td>' + 租约台.安全文本(x.租户) + '</td>' +
      '<td>' + 租约台.安全文本(x.序号) + '</td>' +
      '<td>' + 租约台.安全文本(x.上一已激活号) + '</td>' +
      '<td>' + 租约台.安全文本(x.状态) + '</td>' +
      '<td>—</td>' +
      '<td>' + 租约台.安全文本(租约台.格式化时刻(x.时刻)) + '</td>';
    轨.appendChild(tr);
  }
  for (const x of 拒) {
    const tr = document.createElement('tr');
    tr.innerHTML =
      '<td>拒回轨</td>' +
      '<td>' + 租约台.安全文本(x.租约号) + '</td>' +
      '<td>' + 租约台.安全文本(x.租户) + '</td>' +
      '<td>' + 租约台.安全文本(x.序号) + '</td>' +
      '<td>' + 租约台.安全文本(x.上一已激活号) + '</td>' +
      '<td>' + 租约台.安全文本(x.状态) + '</td>' +
      '<td>' + 租约台.安全文本(x.原因) + '</td>' +
      '<td>' + 租约台.安全文本(租约台.格式化时刻(x.时刻)) + '</td>';
    轨.appendChild(tr);
  }
}

async function 刷新全部() {
  await 刷新闸快照();
  await 刷新租约();
  await 刷新顺序();
}

document.getElementById('申领钮').onclick = async () => {
  const msg = document.getElementById('申领消息');
  try {
    const row = await 租约台.postJSON('/api/租约/申领', {
      池键: document.getElementById('申领池').value,
      租户: document.getElementById('申领租户').value,
      租期分钟: Number(document.getElementById('申领分钟').value),
      序号: Number(document.getElementById('申领序号').value || 0),
      立即生效: document.getElementById('申领立即').value === '1',
    });
    msg.textContent = '已申领 ' + row.租约号 + ' 状态 ' + row.状态;
    await 刷新全部();
  } catch (e) {
    msg.textContent = e.message;
  }
};

document.getElementById('刷新钮').onclick = () => 刷新全部();
document.getElementById('刷新顺序钮').onclick = () => 刷新顺序();
document.getElementById('状态筛').onchange = () => 刷新租约();

填池下拉(document.getElementById('申领池'));
刷新全部();
