const chart = echarts.init(document.getElementById('chart'));

const option = {
  backgroundColor: '#d3d3d3',
  tooltip: { formatter: params => params.dataType === 'node' ? `Scene ${params.data.name}` : '' },
  series: [{
    type: 'graph',
    layout: 'force',
    roam: true,
    draggable: true,
    label: { show: true, color: '#ffffff', fontWeight: 600 },
    edgeSymbol: ['none', 'arrow'],
    edgeSymbolSize: 6,
    lineStyle: { color: '#8b949e', opacity: 0.5, width: 1, curveness: 0.1 },
    emphasis: { focus: 'adjacency', lineStyle: { width: 2, color: '#ffffff' } },
    force: { repulsion: 220, edgeLength: 80, gravity: 0.05 },
    data: GRAPH_DATA.nodes,
    links: GRAPH_DATA.links,
  }]
};

chart.setOption(option);
window.addEventListener('resize', () => chart.resize());

const modal = document.getElementById('modal');
const modalTitle = document.getElementById('modal-title');
const modalText = document.getElementById('modal-text');
document.getElementById('close-modal').addEventListener('click', () => modal.classList.add('hidden'));
modal.addEventListener('click', e => { if (e.target === modal) modal.classList.add('hidden'); });

chart.on('click', params => {
  if (params.dataType !== 'node') return;
  modalTitle.textContent = `Scene ${params.data.name}`;
  modalText.textContent = params.data.description || '(no description)';
  modal.classList.remove('hidden');
});
