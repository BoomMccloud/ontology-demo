/* Render the same relationship graph in a research page or a chat message. */
(function () {
  function renderNode(node, sourceLabel) {
    const chip = document.createElement("span");
    chip.className = "relationship-graph-node";

    const type = document.createElement("span");
    type.className = "relationship-graph-type";
    type.textContent = node.type_label;
    chip.appendChild(type);

    const name = document.createElement(node.href ? "a" : "span");
    name.textContent = node.name;
    if (node.href) name.href = node.href;
    chip.appendChild(name);

    if (node.source_href) {
      const source = document.createElement("a");
      source.className = "relationship-graph-source";
      source.href = node.source_href;
      source.textContent = sourceLabel;
      chip.appendChild(source);
    }
    return chip;
  }

  function render(graph) {
    const section = document.createElement("section");
    section.className = "relationship-graph";
    const heading = document.createElement("h2");
    heading.textContent = graph.heading;
    section.appendChild(heading);

    if (!graph.paths.length) {
      const empty = document.createElement("p");
      empty.textContent = graph.empty;
      section.appendChild(empty);
      return section;
    }

    const nodes = new Map(graph.nodes.map((node) => [node.id, node]));
    const paths = document.createElement("ul");
    paths.className = "relationship-graph-paths";
    for (const path of graph.paths) {
      const row = document.createElement("li");
      row.className = "relationship-graph-path";
      let current = path.start_id;
      row.appendChild(renderNode(nodes.get(current), graph.source_label));
      for (const edgeIndex of path.edge_indexes) {
        const edge = graph.edges[edgeIndex];
        const forward = edge.from_id === current;
        const relation = document.createElement("span");
        relation.className = "relationship-graph-edge";
        relation.textContent = forward ? `${edge.label} →` : `← ${edge.label}`;
        row.appendChild(relation);
        current = forward ? edge.to_id : edge.from_id;
        row.appendChild(renderNode(nodes.get(current), graph.source_label));
      }
      paths.appendChild(row);
    }
    section.appendChild(paths);
    return section;
  }

  window.RelationshipGraph = { render };
  for (const mount of document.querySelectorAll("[data-relationship-graph]")) {
    const data = document.getElementById(mount.dataset.relationshipGraph);
    if (data) mount.appendChild(render(JSON.parse(data.textContent)));
  }
})();
