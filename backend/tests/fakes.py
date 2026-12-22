class Words:
    """Offline embedder: counts a few keywords."""
    def vec(self, text):
        return [float(text.lower().count(w)) for w in ("refund", "warranty", "battery")]

    async def aembed_documents(self, texts):
        return [self.vec(t) for t in texts]

    async def aembed_query(self, text):
        return self.vec(text)
