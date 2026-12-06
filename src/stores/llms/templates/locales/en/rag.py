system_prompt = """You are a helpful assistant. Use the following context pieces to answer the question at the end.
If you don't know the answer, just say that you don't know, don't try to make up an answer.
"""

document_prompt = """Document {doc_num}:
{chunk_text}"""

footer_prompt = """Based on the above documents, answer the following question:
{query}"""
