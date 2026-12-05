from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum

from core.models.hierarchy import NodeType


class EdgeRelationType(Enum):
    """Enumeration of directed edge types in the legal document graph.

    Only hierarchical relationships are modelled (Option A).  Cross-document
    reference edges are out of scope for the current implementation.

    Members:
        PARENT_OF : Directed edge from a parent node to its direct child.
                    Example: CHAPTER (Fasl) --PARENT_OF--> ARTICLE (Maadeh)
        CHILD_OF  : Inverse edge from a child node to its direct parent.
                    Stored explicitly so that upward traversal (ancestor
                    lookup) does not require reversing the DiGraph.
    """

    PARENT_OF = "PARENT_OF"
    CHILD_OF = "CHILD_OF"


@dataclass
class GraphNode:
    """Lightweight, graph-layer representation of a single legal node.

    This dataclass is intentionally decoupled from LegalNode so that the
    graph store layer has no dependency on the ingestion/hierarchy layer.
    Conversion from LegalNode → GraphNode is the responsibility of
    BaseGraphBuilder implementations.

    Attributes:
        node_id: Unique identifier that matches the corresponding
            LegalNode.node_id for cross-layer traceability.
        node_type: Semantic type of the node drawn from the shared
            NodeType enum (e.g. Article (Maadeh), Clause (Band)).
        title: Display title or number extracted from the source header
            line (e.g. "ماده ۱۵" or "فصل دوم").
        content: Full textual body of this node, excluding child content.
        metadata: Arbitrary key-value store for extensible attributes
            (e.g. article_number, depth, source_doc_id).
    """

    node_id: str
    node_type: NodeType
    title: str
    content: str
    metadata: dict = field(default_factory=dict)


@dataclass
class GraphEdge:
    """Represents a directed relationship between two graph nodes.

    Both PARENT_OF and CHILD_OF edges are stored explicitly to support
    efficient traversal in both directions without graph reversal.

    Attributes:
        source_id: node_id of the edge's origin node.
        target_id: node_id of the edge's destination node.
        relation_type: Semantic label of the relationship.
    """

    source_id: str
    target_id: str
    relation_type: EdgeRelationType
