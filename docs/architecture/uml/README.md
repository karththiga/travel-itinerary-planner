# ExploreLanka UML diagrams

PlantUML sources (`*.puml`) with rendered PNG (for Word/slides) and SVG (zoomable) copies.
`exploreLanka-uml-diagrams.pdf` bundles all fourteen, one per A3 page.

| Type | File | Shows |
|---|---|---|
| Use case | `use-case` | Traveller and Administrator goals; Open-Meteo, PayHere, Resend, Ollama |
| ER | `er-chen` | Chen notation (entities, attribute ellipses, relationship diamonds, 1/N/M, double lines for total participation, SAVED_TRIP as a weak entity) |
| ER | `er` | Same data in crow's-foot notation, one box per MongoDB collection |
| Class | `class-domain` | Domain model in Enterprise Architect style: attributes (#), operations (+), role names, multiplicities, composition/aggregation |
| Class | `class-backend` | Express routes → controllers → services → repositories → models |
| Class | `class-intelligence` | FastAPI routers and the relevance, context, ranking, diversity, KG, route, repair and assistant modules |
| Class | `class-mobile` | Flutter app shell, screens, repositories, models, ApiService |
| Sequence | `sequence-recommend` | Recommendations and feedback |
| Sequence | `sequence-itinerary` | Itinerary generation |
| Sequence | `sequence-repair` | Live itinerary repair |
| Sequence | `sequence-assistant` | RAG travel assistant |
| Sequence | `sequence-booking` | Hotel booking and PayHere payment |
| Activity | `activity-journey` | End-to-end traveller journey |
| Activity | `activity-recommendation` | Recommendation pipeline with fallbacks |

`style.iuml` holds the shared styling; `style-ea.iuml` gives the class diagrams the Enterprise Architect look.
`er_chen.py` draws the Chen ER diagram with Graphviz (`er-chen.dot` is its output).

## Regenerate

```sh
brew install plantuml
cd docs/architecture/uml
PLANTUML_LIMIT_SIZE=16384 plantuml -tpng *.puml
PLANTUML_LIMIT_SIZE=16384 plantuml -tsvg *.puml
python3 er_chen.py   # needs Graphviz: brew install graphviz
```

`PLANTUML_LIMIT_SIZE` is needed because `class-backend` is wider than PlantUML's default 4096 px cap.
