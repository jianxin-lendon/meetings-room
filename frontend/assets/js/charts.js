/* Minimal dependency-free canvas charts. */
var Charts = (function () {
  function setup(canvas) {
    var ratio = window.devicePixelRatio || 1;
    var rect = canvas.getBoundingClientRect();
    var width = Math.max(240, rect.width || canvas.parentNode.clientWidth || 320);
    var height = Math.max(140, rect.height || 220);
    canvas.width = Math.round(width * ratio);
    canvas.height = Math.round(height * ratio);
    var ctx = canvas.getContext('2d');
    ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
    ctx.clearRect(0, 0, width, height);
    ctx.font = '12px "Segoe UI", "Microsoft YaHei", sans-serif';
    return { ctx: ctx, width: width, height: height };
  }

  function niceMax(value) {
    if (value <= 5) return 5;
    var magnitude = Math.pow(10, Math.floor(Math.log10(value)));
    return Math.ceil(value / magnitude) * magnitude;
  }

  function axes(ctx, box, max, padding) {
    var pad = padding || { left: 44, right: 12, top: 14, bottom: 32 };
    ctx.strokeStyle = '#e2e8f0';
    ctx.fillStyle = '#94a3b8';
    ctx.lineWidth = 1;
    for (var i = 0; i <= 4; i++) {
      var y = pad.top + (box.height - pad.top - pad.bottom) * (i / 4);
      ctx.beginPath();
      ctx.moveTo(pad.left, y);
      ctx.lineTo(box.width - pad.right, y);
      ctx.stroke();
      ctx.textAlign = 'right';
      ctx.textBaseline = 'middle';
      ctx.fillText(String(Math.round(max * (1 - i / 4))), pad.left - 6, y);
    }
    return pad;
  }

  function bar(canvas, items, options) {
    var conf = options || {};
    var box = setup(canvas);
    var ctx = box.ctx;
    var values = items.map(function (item) { return Number(item.value) || 0; });
    var max = niceMax(Math.max.apply(null, values.concat([1])));
    var pad = axes(ctx, box, max, conf.padding);
    var innerW = box.width - pad.left - pad.right;
    var innerH = box.height - pad.top - pad.bottom;
    var step = innerW / Math.max(1, items.length);
    var barW = Math.max(6, Math.min(conf.maxBarWidth || 40, step * 0.62));
    items.forEach(function (item, index) {
      var value = Number(item.value) || 0;
      var h = innerH * (value / max);
      var x = pad.left + step * index + (step - barW) / 2;
      var y = pad.top + innerH - h;
      var gradient = ctx.createLinearGradient(0, y, 0, y + h);
      gradient.addColorStop(0, item.color || '#2563eb');
      gradient.addColorStop(1, item.color2 || '#7dd3fc');
      ctx.fillStyle = gradient;
      if (h > 0.5) {
        ctx.beginPath();
        var radius = Math.min(4, barW / 2);
        ctx.moveTo(x, y + h);
        ctx.lineTo(x, y + radius);
        ctx.quadraticCurveTo(x, y, x + radius, y);
        ctx.lineTo(x + barW - radius, y);
        ctx.quadraticCurveTo(x + barW, y, x + barW, y + radius);
        ctx.lineTo(x + barW, y + h);
        ctx.closePath();
        ctx.fill();
      }
      ctx.fillStyle = '#64748b';
      ctx.textAlign = 'center';
      ctx.textBaseline = 'top';
      if (items.length <= 26) ctx.fillText(String(item.label), x + barW / 2, pad.top + innerH + 8);
      if (conf.showValue && value) {
        ctx.fillStyle = '#334155';
        ctx.textBaseline = 'bottom';
        ctx.fillText(String(value), x + barW / 2, y - 2);
      }
    });
    return box;
  }

  function line(canvas, labels, series) {
    var box = setup(canvas);
    var ctx = box.ctx;
    var all = [];
    series.forEach(function (item) { all = all.concat(item.values.map(Number)); });
    var max = niceMax(Math.max.apply(null, all.concat([1])));
    var pad = axes(ctx, box, max);
    var innerW = box.width - pad.left - pad.right;
    var innerH = box.height - pad.top - pad.bottom;
    var stepX = labels.length > 1 ? innerW / (labels.length - 1) : 0;

    series.forEach(function (item) {
      ctx.strokeStyle = item.color || '#2563eb';
      ctx.lineWidth = 2;
      ctx.beginPath();
      item.values.forEach(function (value, index) {
        var x = pad.left + stepX * index;
        var y = pad.top + innerH - innerH * ((Number(value) || 0) / max);
        if (index === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
      });
      ctx.stroke();
      ctx.fillStyle = item.color || '#2563eb';
      item.values.forEach(function (value, index) {
        var x = pad.left + stepX * index;
        var y = pad.top + innerH - innerH * ((Number(value) || 0) / max);
        ctx.beginPath();
        ctx.arc(x, y, 2.6, 0, Math.PI * 2);
        ctx.fill();
      });
    });

    ctx.fillStyle = '#94a3b8';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'top';
    var every = Math.max(1, Math.ceil(labels.length / 8));
    labels.forEach(function (label, index) {
      if (index % every !== 0 && index !== labels.length - 1) return;
      var x = pad.left + stepX * index;
      ctx.fillText(String(label).slice(5), x, pad.top + innerH + 8);
    });
    return box;
  }

  function donut(canvas, items) {
    var box = setup(canvas);
    var ctx = box.ctx;
    var total = items.reduce(function (sum, item) { return sum + (Number(item.value) || 0); }, 0);
    var cx = box.width / 2;
    var cy = box.height / 2;
    var radius = Math.min(box.width, box.height) / 2 - 12;
    if (!total) {
      ctx.fillStyle = '#94a3b8';
      ctx.textAlign = 'center';
      ctx.fillText('暂无数据', cx, cy);
      return box;
    }
    var start = -Math.PI / 2;
    items.forEach(function (item) {
      var value = Number(item.value) || 0;
      if (!value) return;
      var angle = (value / total) * Math.PI * 2;
      ctx.beginPath();
      ctx.moveTo(cx, cy);
      ctx.arc(cx, cy, radius, start, start + angle);
      ctx.closePath();
      ctx.fillStyle = item.color || '#2563eb';
      ctx.fill();
      start += angle;
    });
    ctx.globalCompositeOperation = 'destination-out';
    ctx.beginPath();
    ctx.arc(cx, cy, radius * 0.62, 0, Math.PI * 2);
    ctx.fill();
    ctx.globalCompositeOperation = 'source-over';
    ctx.fillStyle = '#0f172a';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.font = 'bold 18px "Segoe UI", sans-serif';
    ctx.fillText(String(total), cx, cy - 6);
    ctx.font = '11px "Segoe UI", sans-serif';
    ctx.fillStyle = '#64748b';
    ctx.fillText('总预订', cx, cy + 12);
    return box;
  }

  function heatmap(host, data) {
    if (!host) return;
    var max = 1;
    data.grid.forEach(function (row) { row.forEach(function (v) { if (v > max) max = v; }); });
    var html = '<div class="hm-row"><span></span>' + data.hours.map(function (h) {
      return '<span class="muted center">' + h + '</span>';
    }).join('') + '</div>';
    data.grid.forEach(function (row, index) {
      html += '<div class="hm-row"><span class="muted">' + data.weekdays[index] + '</span>' +
        row.map(function (value) {
          var ratio = value / max;
          var bg = value ? 'rgba(37, 99, 235, ' + (0.12 + ratio * 0.78).toFixed(2) + ')' : '#f1f5f9';
          return '<span class="hm-cell" title="' + data.weekdays[index] + ' ' + data.hours[index] + ' 时：' + value + ' 场" style="background:' + bg + '"></span>';
        }).join('') + '</div>';
    });
    host.innerHTML = html;
  }

  return { bar: bar, line: line, donut: donut, heatmap: heatmap };
})();
