(() => {
    const source = document.querySelector('#report-data');
    if (!source) return;
    const reports = JSON.parse(source.textContent);
    const colors = ['bronze','series-cocoa','success','sand','danger','series-rosewood','series-sage','warning'];
    const format = new Intl.NumberFormat('en-IN', {style:'currency', currency:'INR'});
    function draw() {
        const styles = getComputedStyle(document.body);
        const palette = colors.map(name => styles.getPropertyValue('--' + name).trim());
        document.querySelectorAll('[data-chart]').forEach(canvas => {
            const report = reports[canvas.dataset.chart];
            if (!canvas.parentElement.nextElementSibling) {
                const details = document.createElement('details');
                const summary = document.createElement('summary');
                summary.textContent = 'View chart data';
                details.append(summary);
                const list = document.createElement('ul');
                report.labels.forEach((label, index) => {
                    const item = document.createElement('li');
                    item.textContent = label + ' · ' + report.series.map(series => {
                        const value = series.data[index];
                        return series.label + ' ' + (report.money ? format.format(value) : value);
                    }).join(', ');
                    list.append(item);
                });
                details.append(list);
                canvas.parentElement.after(details);
            }
            const round = ['pie','doughnut'].includes(report.kind);
            const multiple = report.series.length > 1;
            Chart.getChart(canvas)?.destroy();
            const datasets = report.series.map((series, i) => {
                const color = multiple ? [palette[2],palette[4]][i] : palette[0];
                return {...series, backgroundColor:round ? palette : color,
                    borderColor:round ? styles.getPropertyValue('--surface') : color,
                    borderWidth:2, tension:0.28, borderRadius:5, maxBarThickness:42};
            });
            new Chart(canvas, {
                type:report.kind, data:{labels:report.labels, datasets},
                options:{
                    responsive:true, maintainAspectRatio:false, animation:false,
                    color:styles.color,
                    scales:round ? {} : {
                        x:{grid:{display:false}, ticks:{color:styles.color, maxTicksLimit:8}},
                        y:{beginAtZero:true, grid:{color:styles.getPropertyValue('--line')},
                            ticks:{color:styles.color, precision:0, callback:v => report.money ? format.format(v) : v}}
                    },
                    plugins:{
                        legend:{display:round || multiple,position:'bottom',labels:{usePointStyle:true,boxHeight:7}},
                        tooltip:{callbacks:{label:ctx => ctx.dataset.label + ': ' +
                            (report.money ? format.format(ctx.raw) : ctx.raw)}}
                    }
                }
            });
        });
    }
    draw();
    window.addEventListener('panel-theme',draw);
})();
