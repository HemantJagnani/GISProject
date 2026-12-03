import type { AccessNetwork, AccessPath, CandidateAccess, InspectionSite } from '../types/flood';

function closestNode(nodes: AccessNetwork['nodes'], point: InspectionSite['center']) {
  const longitudeScale = Math.cos(point[0] * Math.PI / 180);
  let index = -1;
  let distance = Infinity;
  nodes.forEach(([lat, lon], i) => {
    const metres = 111_195 * Math.hypot(lat - point[0], (lon - point[1]) * longitudeScale);
    if (metres < distance) {
      index = i;
      distance = metres;
    }
  });
  return { index, distance };
}

function shortestPath(network: AccessNetwork, origin: number, target: number, excluded: Set<number>): AccessPath | null {
  const adjacency: { edge: number; end: number }[][] = network.nodes.map(() => []);
  network.edges.forEach(({ a, b }, edge) => {
    if (excluded.has(edge)) return;
    adjacency[a].push({ edge, end: b });
    adjacency[b].push({ edge, end: a });
  });
  const distance = network.nodes.map(() => Infinity);
  const previous: ({ edge: number; node: number } | undefined)[] = [];
  const pending = new Set([origin]);
  distance[origin] = 0;
  while (pending.size) {
    let current = -1;
    for (const node of pending) {
      if (current === -1 || distance[node] < distance[current]) current = node;
    }
    if (current === target) break;
    pending.delete(current);
    for (const { edge, end } of adjacency[current]) {
      const candidate = distance[current] + network.edges[edge].metres;
      if (candidate >= distance[end]) continue;
      distance[end] = candidate;
      previous[end] = { edge, node: current };
      pending.add(end);
    }
  }
  if (!Number.isFinite(distance[target])) return null;
  const lines: AccessPath['lines'] = [];
  for (let node = target; node !== origin;) {
    const step = previous[node]!;
    lines.push(network.edges[step.edge].coords);
    node = step.node;
  }
  return { lines: lines.reverse(), metres: distance[target] };
}

export function compareAccess(
  network: AccessNetwork, from: Pick<InspectionSite, 'center'>, to: Pick<InspectionSite, 'center'>,
): CandidateAccess | null {
  if (!network.nodes.length) return null;
  const start = closestNode(network.nodes, from.center);
  const finish = closestNode(network.nodes, to.center);
  if (start.index === finish.index) return null;
  return {
    baseline: shortestPath(network, start.index, finish.index, new Set()),
    avoidingRadar: shortestPath(network, start.index, finish.index, new Set(network.radar_overlap)),
    gaps: [[from.center, network.nodes[start.index]], [to.center, network.nodes[finish.index]]],
    gapMetres: [start.distance, finish.distance],
  };
}
