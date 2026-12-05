from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass

from core.models.graph import GraphEdge, GraphNode
from core.models.hierarchy import HierarchyTree


@dataclass
class GraphBuildResult:
    """Value object returned by BaseGraphBuilder.build().

    Bundles the two output collections so the caller receives a single,
    strongly-typed object rather than an untyped tuple.

    Attributes:
        nodes: All GraphNode instances extracted from the HierarchyTree.
        edges: All GraphEdge instances (both PARENT_OF and CHILD_OF
               directions) extracted from the HierarchyTree.
    """

    nodes: list[GraphNode]
    edges: list[GraphEdge]


class BaseGraphBuilder(ABC):
    """Contract for converting a HierarchyTree into graph primitives.

    Implementations traverse the HierarchyTree produced by a
    BaseHierarchyExtractor and emit GraphNode / GraphEdge objects that
    can be fed directly into a BaseGraphStore.

    Single Responsibility: tree-to-graph translation only.
    No storage, no retrieval, no embedding logic belongs here.
    """

    @abstractmethod
    def build(self, tree: HierarchyTree) -> GraphBuildResult:
        """Traverse a HierarchyTree and produce all graph primitives.

        For every LegalNode in the tree, one GraphNode is emitted.
        For every parent-child pair, two GraphEdge objects are emitted:
            parent --PARENT_OF--> child
            child  --CHILD_OF --> parent

        Args:
            tree: HierarchyTree produced by a BaseHierarchyExtractor.

        Returns:
            GraphBuildResult containing the complete lists of nodes
            and edges ready to be inserted into a BaseGraphStore.
        """
        raise NotImplementedError
