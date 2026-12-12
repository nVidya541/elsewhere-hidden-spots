import os
from typing import TypedDict


class GuideState(TypedDict):
    place: dict
    result: str


async def generate_guide(place: dict) -> str:
    if not os.getenv("OPENAI_API_KEY"):
        tags = place.get("tags", {})
        return (
            f"{place.get('name', 'This place')} is listed as {place.get('category', 'a local place')} in OpenStreetMap. "
            f"Check the map listing for access details and opening hours{(' (' + tags['opening_hours'] + ')') if tags.get('opening_hours') else ''}. "
            "This is a metadata-based note, not a verified local recommendation; confirm current conditions before visiting."
        )

    from langchain_core.prompts import ChatPromptTemplate
    from langchain_openai import ChatOpenAI
    from langgraph.graph import END, StateGraph

    async def write_guide(state: GuideState) -> GuideState:
        prompt = ChatPromptTemplate.from_messages([
            ("system", "Write a concise responsible travel note using only supplied OpenStreetMap metadata. Do not invent reviews, access, safety, or opening details. Explicitly say when information is missing."),
            ("human", "Place: {name}\nCategory: {category}\nDescription: {description}\nAddress: {address}\nTags: {tags}\nWrite under 80 words."),
        ])
        chain = prompt | ChatOpenAI(model=os.getenv("OPENAI_MODEL", "gpt-4o-mini"), temperature=0.1)
        response = await chain.ainvoke(state["place"])
        return {"place": state["place"], "result": str(response.content)}

    graph = StateGraph(GuideState)
    graph.add_node("write_guide", write_guide)
    graph.set_entry_point("write_guide")
    graph.add_edge("write_guide", END)
    result = await graph.compile().ainvoke({"place": place, "result": ""})
    return result["result"]
