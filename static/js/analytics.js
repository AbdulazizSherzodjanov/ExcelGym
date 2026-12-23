(() => {
  const canvas = document.getElementById('activity-chart');
  const node = document.getElementById('activity-data');
  if (!canvas || !node) return;
  const data = JSON.parse(node.textContent);
  const ctx = canvas.getContext('2d');
  const dpr = window.devicePixelRatio || 1;
  const width = canvas.clientWidth;
  const height = 180;
  canvas.width = width * dpr;
  canvas.height = height * dpr;
  ctx.scale(dpr, dpr);
  const pad = {l: 30, r: 12, t: 12, b: 24};
  const plotW = width - pad.l - pad.r;
  const plotH = height - pad.t - pad.b;
  const max = Math.max(1, ...data.map(d => Math.max(d.exercises, d.xp / 10)));
  ctx.font = '10px sans-serif';
  ctx.strokeStyle = '#e7ede8';
  ctx.fillStyle = '#819087';
  for (let i = 0; i <= 4; i++) {
    const y = pad.t + plotH * i / 4;
    ctx.beginPath(); ctx.moveTo(pad.l, y); ctx.lineTo(width-pad.r, y); ctx.stroke();
    ctx.fillText(String(Math.round(max * (4-i) / 4)), 2, y+3);
  }
  const step = plotW / Math.max(1, data.length-1);
  const line = (key, color, divisor=1) => {
    ctx.strokeStyle = color; ctx.lineWidth = 2; ctx.beginPath();
    data.forEach((d, i) => {const x=pad.l+i*step, y=pad.t+plotH-(d[key]/divisor/max)*plotH; i?ctx.lineTo(x,y):ctx.moveTo(x,y);});
    ctx.stroke();
  };
  line('exercises', '#168650'); line('xp', '#223a59', 10);
  ctx.fillStyle = '#819087';
  data.forEach((d,i) => { if(i%5===0 || i===data.length-1) ctx.fillText(d.date.slice(5), pad.l+i*step-12, height-5); });
})();
