"""Documentation du module TuniSovereign-AI.

Contributeurs du projet :
- Mraihi Moataz Belleh
- Zouaghi Nour El Houda
- Bouali Oussema
- Labidi Oumaima
"""

from unittest import TestCase
from unittest.mock import patch

from agent.llm_provider import generate_explanation


class LLMProviderTests(TestCase):
    def test_groq_is_preferred(self):
        with patch('agent.llm_provider._load_env_file'), patch('agent.llm_provider._call_groq', return_value='Groq response') as groq, patch('agent.llm_provider._call_ollama') as ollama:
            result, provider = generate_explanation('Original explanation')
        self.assertEqual(result, 'Groq response')
        self.assertEqual(provider, 'Groq')
        groq.assert_called_once()
        ollama.assert_not_called()

    def test_ollama_is_used_when_groq_unavailable(self):
        with patch('agent.llm_provider._load_env_file'), patch('agent.llm_provider._call_groq', return_value=None), patch('agent.llm_provider._call_ollama', return_value='Ollama response') as ollama:
            result, provider = generate_explanation('Original explanation')
        self.assertEqual(result, 'Ollama response')
        self.assertEqual(provider, 'Ollama')
        ollama.assert_called_once()

    def test_deterministic_fallback_when_providers_unavailable(self):
        original = 'Original deterministic explanation'
        with patch('agent.llm_provider._load_env_file'), patch('agent.llm_provider._call_groq', return_value=None), patch('agent.llm_provider._call_ollama', return_value=None):
            result, provider = generate_explanation(original)
        self.assertEqual(result, original)
        self.assertEqual(provider, 'fallback')

    def test_ollama_is_used_when_groq_raises_error(self):
        with patch('agent.llm_provider._load_env_file'), patch('agent.llm_provider._call_groq', side_effect=RuntimeError('offline')), patch('agent.llm_provider._call_ollama', return_value='Ollama response'):
            result, provider = generate_explanation('Original explanation')
        self.assertEqual(result, 'Ollama response')
        self.assertEqual(provider, 'Ollama')
