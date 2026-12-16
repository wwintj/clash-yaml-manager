/* Display-only legacy messages, active anchor navigation, and progressive disclosure hints; no business state. */
(function () {
  'use strict';
  const phrases = JSON.parse(document.getElementById('ui-display-phrases')?.textContent || '{}');
  const labels = JSON.parse(document.getElementById('ui-display-labels')?.textContent || '{}');
  window.displayMessage = value => {
    let text = String(value ?? '');
    for (const [original, translated] of Object.entries(phrases).sort((a,b)=>b[0].length-a[0].length)) text = text.split(original).join(translated);
    return text.replace(/登录尝试过多，请在 (\d+) 秒后重试。/g, '登入嘗試次數過多，請在 $1 秒後重試。')
      .replace(/已成功删除 (\d+) 个服务器临时文件。/g, '已刪除 $1 個伺服器暫存檔案。')
      .replace(/第 (\d+) 行错误：/g, '第 $1 行錯誤：');
  };
  window.displayLabel = value => Object.hasOwn(labels, value) ? labels[value] : String(value ?? '');
  const tabs = [...document.querySelectorAll('.settings-nav a')];
  function markSection() {
    const current = tabs.find(tab => tab.hash === location.hash) || tabs[0];
    tabs.forEach(tab => {
      if (tab === current) tab.setAttribute('aria-current', 'location');
      else tab.removeAttribute('aria-current');
    });
  }
  markSection();
  window.addEventListener('hashchange', markSection);

  document.addEventListener('DOMContentLoaded', () => {
    const advanced = document.getElementById('advanced-options');
    const summary = document.getElementById('advanced-summary');
    const form = document.getElementById('process-form');
    if (advanced && summary && form) {
      const isFixed = form.dataset.fixed === 'true';
      function updateAdvancedSummary() {
        const parts = [];
        const source = document.getElementById('yaml-source');
        const mode = document.getElementById('node-update-mode');
        const geoip = document.getElementById('country-geoip');
        const policies = [...document.querySelectorAll('[name=special_groups]:checked')];
        const auxFilled = [...document.querySelectorAll('#aux-node-rows .node-row')].filter(row =>
          ['.aux-country', '.aux-name', '.aux-link'].some(sel => row.querySelector(sel)?.value.trim())
        ).length;
        const customPolicy = ['policy_country_groups_type', 'policy_special_groups_type']
          .some(id => { const el = document.getElementById(id); return el && el.value !== 'preserve'; });
        const healthPolicy = document.getElementById('health-policy-mode');
        parts.push(source && source.value === 'custom' ? '自訂 YAML' : '預設 YAML');
        if (!isFixed && mode) parts.push(mode.value === 'merge' ? '合併模式' : '取代模式');
        if (auxFilled) parts.push(`輔助節點 ${auxFilled}`);
        if (policies.length) parts.push(`特殊組 ${policies.length}`);
        if (customPolicy) parts.push('自訂策略');
        if (geoip && geoip.value !== 'off') parts.push('GeoIP');
        if (healthPolicy && healthPolicy.value !== 'off') parts.push('健康篩選');
        summary.textContent = parts.join(' · ');
        const hint = document.getElementById('source-hint');
        if (hint && hint.textContent.trim()) advanced.open = true;
      }
      setTimeout(updateAdvancedSummary, 0);
      form.addEventListener('change', updateAdvancedSummary);
      form.addEventListener('input', updateAdvancedSummary);
      document.addEventListener('draft-cleared', () => setTimeout(updateAdvancedSummary, 0));
    }

    document.querySelectorAll('.copy-command-btn').forEach(button => {
      const idle = button.textContent;
      let timer;
      button.addEventListener('click', async () => {
        const text = button.dataset.copyText || '';
        clearTimeout(timer);
        try {
          if (navigator.clipboard && window.isSecureContext) await navigator.clipboard.writeText(text);
          else {
            const area = document.createElement('textarea');
            area.value = text; area.setAttribute('readonly', ''); area.style.position = 'fixed'; area.style.opacity = '0';
            document.body.appendChild(area); area.select();
            const ok = document.execCommand('copy');
            area.remove();
            if (!ok) throw Error('copy');
          }
          button.textContent = '已複製';
        } catch (_) {
          button.textContent = '複製失敗';
        }
        timer = setTimeout(() => { button.textContent = idle; }, 1800);
      });
    });
  });
})();
