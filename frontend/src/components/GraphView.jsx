import { useCallback, useEffect, useMemo, useState } from 'react'
import ReactFlow, {
  Background,
  Controls,
  Handle,
  MiniMap,
  Position,
  ReactFlowProvider,
  useEdgesState,
  useNodesState,
  useReactFlow,
} from 'reactflow'
import 'reactflow/dist/style.css'

const TYPE_COLORS = {
  program: 'linear-gradient(135deg, #1d4ed8, #3b82f6)',
  variable: 'linear-gradient(135deg, #6d28d9, #8b5cf6)',
  copybook: 'linear-gradient(135deg, #0e7490, #06b6d4)',
  file: 'linear-gradient(135deg, #047857, #10b981)',
  table: 'linear-gradient(135deg, #b45309, #f59e0b)',
  section: 'linear-gradient(135deg, #4b5563, #6b7280)',
}

const COMMUNITY_RING = [
  '#3b82f6',
  '#8b5cf6',
  '#06b6d4',
  '#10b981',
  '#f59e0b',
  '#ec4899',
  '#6366f1',
  '#14b8a6',
]

const NODE_W = 160
const GAP_X = 40
const GAP_Y = 36
const CLUSTER_PAD_X = 60
const CLUSTER_PAD_Y = 50

const nodeTypes = {
  cobol: CobolNode,
}

function CobolNode({ data }) {
  return (
    <div className="cobol-flow-node">
      <Handle type="target" position={Position.Left} style={{ opacity: 0.35 }} />
      <div className="cobol-flow-node-label">{data.label}</div>
      <div className="cobol-flow-node-type">{data.type}</div>
      {data.semanticStatus && data.semanticStatus !== 'unknown' && (
        <div className={`cobol-flow-node-semantic semantic-${data.semanticStatus}`}>
          {data.semanticStatus}
        </div>
      )}
      <Handle type="source" position={Position.Right} style={{ opacity: 0.35 }} />
    </div>
  )
}

function semanticRing(status, fallback) {
  if (status === 'qml') return '#a855f7'
  if (status === 'ambiguous') return '#ef4444'
  if (status === 'high') return '#22c55e'
  if (status === 'medium') return '#f59e0b'
  return fallback
}

function nodeStyle(type, ring, dimmed, semanticStatus) {
  const semanticColor = semanticRing(semanticStatus, ring)
  return {
    background: TYPE_COLORS[type] || '#475569',
    border: `2px solid ${semanticColor}`,
    borderRadius: 10,
    opacity: dimmed ? 0.3 : 1,
    boxShadow: dimmed ? 'none' : `0 4px 14px ${semanticColor}40`,
    width: NODE_W,
  }
}

function buildFlowNodes(nodes, highlightCommunity) {
  const byCommunity = new Map()
  nodes.forEach((n) => {
    const cid = n.properties?.community_id ?? 0
    if (!byCommunity.has(cid)) byCommunity.set(cid, [])
    byCommunity.get(cid).push(n)
  })

  const flowNodes = []
  const communities = [...byCommunity.entries()].sort((a, b) => b[1].length - a[1].length)

  communities.forEach(([, members], communityIndex) => {
    const ring = COMMUNITY_RING[communityIndex % COMMUNITY_RING.length]
    const cols = Math.max(1, Math.ceil(Math.sqrt(members.length)))
    const rows = Math.ceil(members.length / cols)
    const blockW = cols * (NODE_W + GAP_X)
    const originX = CLUSTER_PAD_X + (communityIndex % 3) * (blockW + 200)
    const originY = CLUSTER_PAD_Y + Math.floor(communityIndex / 3) * (rows * (72 + GAP_Y) + 120)

    members.forEach((n, i) => {
      const col = i % cols
      const row = Math.floor(i / cols)
      const cid = n.properties?.community_id ?? 0
      const dimmed = highlightCommunity != null && highlightCommunity !== cid
      const semanticStatus = n.properties?.semantic_status || 'unknown'

      flowNodes.push({
        id: n.id,
        type: 'cobol',
        position: {
          x: originX + col * (NODE_W + GAP_X),
          y: originY + row * (72 + GAP_Y),
        },
        data: {
          label: n.label,
          type: n.type,
          properties: n.properties || {},
          communityId: cid,
          communityLabel: n.properties?.community_label || `Cluster ${cid}`,
          semanticStatus,
        },
        draggable: true,
        selectable: true,
        style: nodeStyle(n.type, ring, dimmed, semanticStatus),
      })
    })
  })

  return flowNodes
}

function GraphFlowCanvas({ graph, highlightCommunity = null, onSelectCommunity }) {
  const [selectedNodeId, setSelectedNodeId] = useState(null)
  const { fitView } = useReactFlow()

  const graphKey = useMemo(
    () => (graph?.nodes || []).map((n) => n.id).sort().join('|'),
    [graph],
  )

  const initialEdges = useMemo(
    () =>
      (graph?.edges || []).map((e, index) => ({
        id: e.id || `edge-${index}`,
        source: e.source,
        target: e.target,
        label: e.relation,
        animated: e.relation === 'calls' || e.relation === 'performs' || e.relation === 'uses',
        style: { stroke: '#64748b', strokeWidth: 1.5 },
        labelStyle: { fill: '#94a3b8', fontSize: 10, fontWeight: 500 },
      })),
    [graph, graphKey],
  )

  const [nodes, setNodes, onNodesChange] = useNodesState([])
  const [edges, setEdges, onEdgesChange] = useEdgesState([])

  const fitGraphView = useCallback(() => {
    requestAnimationFrame(() => {
      try {
        fitView({ padding: 0.2, maxZoom: 1.25, duration: 200 })
      } catch {
        /* canvas not ready */
      }
    })
  }, [fitView])

  useEffect(() => {
    const built = buildFlowNodes(graph?.nodes || [], null)
    setNodes(built)
    setEdges(initialEdges)
    if (built.length) {
      fitGraphView()
    }
  }, [graphKey, graph, initialEdges, setNodes, setEdges, fitGraphView])

  useEffect(() => {
    setNodes((current) =>
      current.map((node) => {
        const cid = node.data?.communityId ?? 0
        const dimmed = highlightCommunity != null && highlightCommunity !== cid
        const ring = COMMUNITY_RING[cid % COMMUNITY_RING.length]
        const semanticStatus = node.data?.semanticStatus || 'unknown'
        return {
          ...node,
          style: nodeStyle(node.data?.type, ring, dimmed, semanticStatus),
        }
      }),
    )
  }, [highlightCommunity, setNodes])

  const selectedNode = useMemo(
    () => nodes.find((node) => node.id === selectedNodeId) || null,
    [nodes, selectedNodeId],
  )

  const onNodeClick = useCallback(
    (_event, node) => {
      setSelectedNodeId(node.id)
      if (onSelectCommunity && node.data?.communityId != null) {
        onSelectCommunity(node.data.communityId)
      }
    },
    [onSelectCommunity],
  )

  const closeDrawer = () => setSelectedNodeId(null)

  if (!graph?.nodes?.length) {
    return (
      <div className="graph-empty">
        <p>No graph data yet. Upload COBOL source from the Dashboard, then click Refresh.</p>
      </div>
    )
  }

  return (
    <div className="graph-container">
      <ReactFlow
        nodes={nodes}
        edges={edges}
        nodeTypes={nodeTypes}
        onNodesChange={onNodesChange}
        onEdgesChange={onEdgesChange}
        onNodeClick={onNodeClick}
        onInit={fitGraphView}
        nodesDraggable
        nodesConnectable={false}
        elementsSelectable
        panOnDrag
        panOnScroll
        zoomOnScroll
        selectionOnDrag={false}
        minZoom={0.1}
        maxZoom={2}
        attributionPosition="bottom-left"
      >
        <Background color="#12182b" gap={24} size={1} />
        <Controls />
        <MiniMap
          nodeColor={(n) => {
            const cid = n.data?.communityId ?? 0
            return COMMUNITY_RING[cid % COMMUNITY_RING.length]
          }}
          style={{ background: '#090d16', border: '1px solid rgba(255,255,255,0.08)' }}
        />
      </ReactFlow>

      {selectedNode && (
        <div className="graph-drawer">
          <div className="drawer-header">
            <h3>Entity details</h3>
            <button type="button" className="drawer-close" onClick={closeDrawer} aria-label="Close">
              &times;
            </button>
          </div>
          <p className="entity-name">{selectedNode.data.label}</p>
          <span className="badge drawer-badge">{selectedNode.data.type}</span>
          {selectedNode.data.communityLabel && (
            <p className="drawer-community">
              Community: <strong>{selectedNode.data.communityLabel}</strong>
            </p>
          )}
          <ul className="drawer-meta-list">
            <li>
              <span>Node ID</span>
              <span className="meta-value">{selectedNode.id}</span>
            </li>
            {selectedNode.data.properties?.source_file && (
              <li>
                <span>Source file</span>
                <span className="meta-value">{selectedNode.data.properties.source_file}</span>
              </li>
            )}
            <li>
              <span>Outbound links</span>
              <span>{edges.filter((e) => e.source === selectedNode.id).length}</span>
            </li>
            <li>
              <span>Inbound links</span>
              <span>{edges.filter((e) => e.target === selectedNode.id).length}</span>
            </li>
          </ul>
        </div>
      )}
    </div>
  )
}

export default function GraphView(props) {
  return (
    <ReactFlowProvider>
      <GraphFlowCanvas {...props} />
    </ReactFlowProvider>
  )
}
