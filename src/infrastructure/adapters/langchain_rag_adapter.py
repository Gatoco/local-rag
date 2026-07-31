"""
LangChainRAGAdapter - Adapter para orquestación RAG con LangChain.

Implementa RAGChainPort usando LangChain chains.
Permite desacoplar RAGService de LangChain directamente.
"""

import logging
from typing import Any

from langchain.chains import create_retrieval_chain
from langchain.chains.combine_documents import create_stuff_documents_chain
from langchain_core.prompts import ChatPromptTemplate



logger = logging.getLogger(__name__)


class LangChainRAGAdapter:
    """
    Adapter que implementa RAGChainPort usando LangChain.

    Este adapter encapsula toda la lógica específica de LangChain,
    permitiendo que RAGService sea agnóstico a la implementación.

    Attributes:
        llm: El modelo de lenguaje (de get_model())
        retriever: El retriever de documentos
        combine_docs_chain: Cadena que combina documentos
        rag_chain: Cadena RAG completa

    Example:
        adapter = LangChainRAGAdapter(
            llm_adapter=llm_adapter,
            doc_store=doc_store_adapter,
            prompt_template="Eres un asistente... {context}... Pregunta: {input}"
        )
        result = adapter.invoke("¿Qué es Python?")
    """

    def __init__(
        self,
        llm_adapter,
        doc_store,
        prompt_template: str,
        top_k: int = 4,
    ):
        """
        Inicializa el adapter con LangChain.

        Args:
            llm_adapter: Adapter del LLM (para obtener el modelo)
            doc_store: Adapter del almacén de documentos
            prompt_template: Template para el prompt RAG
            top_k: Número de documentos a recuperar (debe ser >= 1)

        Raises:
            ValueError: Si top_k es menor a 1 o prompt_template está vacío
        """
        if not isinstance(top_k, int) or top_k < 1:
            raise ValueError(f"top_k debe ser un entero positivo, got {top_k}")
        if not prompt_template or not prompt_template.strip():
            raise ValueError("prompt_template no puede estar vacío")

        self.llm = llm_adapter.get_model()
        self.doc_store = doc_store
        self.prompt_template = prompt_template
        self.top_k = top_k

        try:
            self._initialize_chains()
            logger.info(f"LangChainRAGAdapter inicializado con top_k={top_k}")
        except Exception as e:
            logger.error(f"Error al inicializar cadenas LangChain: {e}")
            raise

    def _initialize_chains(self) -> None:
        """Inicializa las cadenas de LangChain."""
        logger.debug("Inicializando cadenas LangChain...")

        # Crear prompt template
        self.prompt = ChatPromptTemplate.from_template(self.prompt_template)

        # Crear cadena de combinación de documentos
        self.combine_docs_chain = create_stuff_documents_chain(llm=self.llm, prompt=self.prompt)

        # Crear cadena RAG completa
        self.rag_chain = create_retrieval_chain(
            retriever=self.get_retriever(), combine_docs_chain=self.combine_docs_chain
        )

        logger.debug("Cadenas LangChain inicializadas correctamente")

    # Tamaño máximo de input para evitar prompts excesivos (tokens ~ chars/4)
    _MAX_INPUT_CHARS = 8000

    def invoke(self, input_text: str) -> dict[str, Any]:
        """
        Ejecuta la cadena RAG con el input dado.

        Args:
            input_text: La pregunta del usuario

        Returns:
            Diccionario con:
                - answer: La respuesta generada
                - context: Lista de documentos recuperados

        Raises:
            Exception: Si falla la ejecución
        """
        logger.debug(f"Ejecutando RAG chain con input: {input_text[:100]}...")

        # Truncar input excesivamente largo para evitar exceder el contexto del LLM
        if len(input_text) > self._MAX_INPUT_CHARS:
            logger.warning(
                f"Input truncado: {len(input_text)} -> {self._MAX_INPUT_CHARS} caracteres"
            )
            input_text = input_text[: self._MAX_INPUT_CHARS]

        try:
            response = self.rag_chain.invoke({"input": input_text})

            logger.debug(f"RAG chain completada: {len(response.get('context', []))} documentos")

            return {
                "answer": response.get("answer", ""),
                "context": response.get("context", []),
            }

        except Exception as e:
            logger.error(f"Error en RAG chain: {e}", exc_info=True)
            raise

    def get_retriever(self, search_kwargs: dict[str, Any] | None = None) -> Any:
        """
        Obtiene el retriever subyacente.

        Args:
            search_kwargs: Argumentos de búsqueda opcionales (ej. {"k": 10}).
                Si se omite, usa self.top_k.

        Returns:
            El retriever configurado con search_kwargs
        """
        kwargs = {"k": self.top_k}
        if search_kwargs:
            kwargs.update(search_kwargs)
        return self.doc_store.get_retriever(search_kwargs=kwargs)

    def update_retriever_config(self, config: dict[str, Any]) -> None:
        """
        Actualiza la configuración del retriever dinámicamente.

        Claves reconocidas:
            - k: Nuevo valor de top_k (debe ser >= 1)

        Claves desconocidas se ignoran silenciosamente. Un dict vacío no hace nada.

        Args:
            config: Diccionario con la configuración a actualizar
        """
        if not config:
            return
        new_k = config.get("k")
        if new_k is not None:
            if not isinstance(new_k, int) or new_k < 1:
                raise ValueError(f"top_k debe ser un entero positivo, got {new_k}")
            self.top_k = new_k
            # Recrear el retriever con el nuevo top_k
            self.rag_chain = create_retrieval_chain(
                retriever=self.get_retriever(),
                combine_docs_chain=self.combine_docs_chain,
            )
            logger.debug(f"Retriever config actualizado: top_k={self.top_k}")

    def get_chain_info(self) -> dict[str, Any]:
        """
        Obtiene información sobre la cadena RAG.

        Returns:
            Dict con información de la configuración
        """
        return {
            "type": "langchain",
            "top_k": self.top_k,
            "prompt_template": self.prompt_template[:100] + "...",
        }
