from __future__ import annotations

from abc import ABC, abstractmethod

from core.models.graph import GraphEdge, GraphNode


class BaseGraphStore(ABC):
    """Contract for graph storage backends.

    Concrete implementations (NetworkX, future Neo4j) are fully
    interchangeable through this interface.  No business logic is
    permitted in this layer.

    Design notes:
        - Both PARENT_OF and CHILD_OF edges must be stored by the
          concrete implementation to support bidirectional traversal.
        - persist() / load() operate on an implementation-defined path
          so that the graph survives across Kaggle sessions.
    """

    @abstractmethod
    def add_node(self, node: GraphNode) -> None:
        """Add a single node to the graph.

        If a node with the same node_id already exists, the implementation
        must overwrite it (upsert semantics).

        Args:
            node: GraphNode instance to insert or update.
        """
        raise NotImplementedError

    @abstractmethod
    def add_edge(self, edge: GraphEdge) -> None:
        """Add a directed edge between two existing nodes.

        Both source_id and target_id must already be present in the graph.
        Implementations should raise ValueError if either node is missing.

        Args:
            edge: GraphEdge describing the relationship.

        Raises:
            ValueError: If source_id or target_id does not exist in the graph.
        """
        raise NotImplementedError

    @abstractmethod
    def get_node(self, node_id: str) -> GraphNode | None:
        """Retrieve a single node by its identifier.

        Args:
            node_id: Unique identifier of the target node.

        Returns:
            The matching GraphNode, or None if not found.
        """
        raise NotImplementedError

    @abstractmethod
    def get_children(self, node_id: str) -> list[GraphNode]:
        """Return all direct children of the given node.

        Traverses outgoing PARENT_OF edges from node_id.

        Args:
            node_id: Unique identifier of the parent node.

        Returns:
            Ordered list of direct child GraphNodes.
            Empty list if the node has no children or does not exist.
        """
        raise NotImplementedError

    @abstractmethod
    def get_parent(self, node_id: str) -> GraphNode | None:
        """Return the direct parent of the given node.

        Traverses the single outgoing CHILD_OF edge from node_id.

        Args:
            node_id: Unique identifier of the child node.

        Returns:
            The parent GraphNode, or None if node_id is the root or
            does not exist in the graph.
        """
        raise NotImplementedError

    @abstractmethod
    def get_ancestors(self, node_id: str) -> list[GraphNode]:
        """Return the direct-path ancestors from node_id up to the root.

        Only the spine of the tree is returned (Option A) — siblings at
        each level are excluded.  The list is ordered from immediate
        parent to root.

        Example path for a Clause (Band):
            [Article (Maadeh), Chapter (Fasl), Document]

        Args:
            node_id: Unique identifier of the starting node.

        Returns:
            Ordered list of ancestor GraphNodes, nearest-first.
            Empty list if node_id is the root or does not exist.
        """
        raise NotImplementedError

    @abstractmethod
    def persist(self, path: str) -> None:
        """Serialize the entire graph to disk.

        The serialization format is implementation-defined.
        NetworkX implementation uses pickle for full fidelity.

        Args:
            path: Absolute file path for the serialized graph
                (e.g. /kaggle/working/graph_store/graph.pkl).
        """
        raise NotImplementedError

    @abstractmethod
    def load(self, path: str) -> None:
        """Deserialize a previously persisted graph from disk.

        Replaces the current in-memory graph entirely.

        Args:
            path: Absolute file path of the serialized graph.

        Raises:
            FileNotFoundError: If the path does not exist.
        """
        raise NotImplementedError
