import os
from google.adk.agents import Agent
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.adk.tools import google_search
from google.genai import types  # Para criar conteúdos (Content e Part)
from datetime import date
from dotenv import load_dotenv
import textwrap # Para formatar melhor a saída de texto
from IPython.display import display, Markdown # Para exibir texto formatado no Colab
import requests # Para fazer requisições HTTP
import warnings
from flask import Flask, request, jsonify, render_template_string


load_dotenv()
warnings.filterwarnings("ignore")

GOOGLE_API_KEY = os.environ["GOOGLE_API_KEY"]
MODEL_NAME = os.getenv("GEMINI_MODEL", "gemini-3-flash-preview")

app = Flask(__name__)

# HTML template for the web interface
HTML_TEMPLATE = '''
<!DOCTYPE html>
<html>
<head>
    <title>Sistema de Criação de Posts para Instagram</title>
    <style>
        body { font-family: Arial, sans-serif; max-width: 800px; margin: 0 auto; padding: 20px; }
        .result { margin: 20px 0; padding: 15px; border: 1px solid #ddd; border-radius: 5px; }
        .loading { display: none; }
    </style>
</head>
<body>
    <h1>🚀 Sistema de Criação de Posts para Instagram</h1>
    <form id="postForm">
        <input type="text" id="topic" name="topic" placeholder="Digite o tópico para o post" required>
        <button type="submit">Criar Post</button>
    </form>
    <div id="loading" class="loading">Processando...</div>
    <div id="results"></div>

    <script>
        document.getElementById('postForm').onsubmit = async (e) => {
            e.preventDefault();
            const topic = document.getElementById('topic').value;
            document.getElementById('loading').style.display = 'block';
            document.getElementById('results').innerHTML = '';
            
            try {
                const response = await fetch('/create_post', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ topic: topic })
                });
                const data = await response.json();
                
                let resultsHtml = '';
                for (const [agent, result] of Object.entries(data)) {
                    resultsHtml += `
                        <div class="result">
                            <h3>${agent}</h3>
                            <pre>${result}</pre>
                        </div>
                    `;
                }
                document.getElementById('results').innerHTML = resultsHtml;
            } catch (error) {
                document.getElementById('results').innerHTML = `<div class="error">Erro: ${error.message}</div>`;
            } finally {
                document.getElementById('loading').style.display = 'none';
            }
        };
    </script>
</body>
</html>
'''

# Função auxiliar que envia uma mensagem para um agente via Runner e retorna a resposta final
def call_agent(agent: Agent, message_text: str) -> str:
    # Cria um serviço de sessão em memória
    session_service = InMemorySessionService()
    # Cria uma nova sessão (você pode personalizar os IDs conforme necessário)
    session = session_service.create_session(app_name=agent.name, user_id="user1", session_id="session1")
    # Cria um Runner para o agente
    runner = Runner(agent=agent, app_name=agent.name, session_service=session_service)
    # Cria o conteúdo da mensagem de entrada
    content = types.Content(role="user", parts=[types.Part(text=message_text)])

    final_response = ""
    # Itera assincronamente pelos eventos retornados durante a execução do agente
    for event in runner.run(user_id="user1", session_id="session1", new_message=content):
        if event.is_final_response():
          for part in event.content.parts:
            if part.text is not None:
              final_response += part.text
              final_response += "\n"
    return final_response

# Função auxiliar para exibir texto formatado em Markdown no Colab
def to_markdown(text):
  text = text.replace('•', '  *')
  return Markdown(textwrap.indent(text, '> ', predicate=lambda _: True))

##########################################
# --- Agente 1: Buscador de Notícias --- #
##########################################
def agente_buscador(topico, data_de_hoje):
    buscador = Agent(
        name="agente_buscador",
        model=MODEL_NAME,
        instruction="""
        Você é um assistente de pesquisa, e a sua tarefa é usar a ferramenta de busca do Google (google_search)
        para recupear as últimas noticias de lançamento muito relevantes sobre o tópico abaixo.
        Foque em no máximo 5 lançamentos relevantes, com base no quantidade e entusiasmo das noticias sobre ele.
        Se um tema tiver poucas notícias ou reações entusiasmadas, é possivel que ele não seja tão relevante assim e
        pode ser subistituido por outro que tenha mais.
        Esses lançamentos relevantes devem ser atuais, de no máximo um mês antes da data de hoje.
        """,
         description="Agente que busca notícias sobre o tópico indicado no Google",
         tools=[google_search],
    )

    entrada_do_agente_buscador = f"Tópico: {topico}\nData de hoje: {data_de_hoje}"
    # Executa o agente
    lancamentos_buscados = call_agent(buscador, entrada_do_agente_buscador)
    return lancamentos_buscados

################################################
# --- Agente 2: Planejador de posts --- #
################################################
def agente_planejador(topico, lancamentos_buscados):
    planejador = Agent(
        name="agente_planejador",
        model=MODEL_NAME,
        # Inserir as instruções do Agente Planejador #################################################
        instruction="""
        Você é um planejado de conteúdo especialista em redes socias, Com base na lista de
        lançamentos mais recentes e relevantes buscador, você deve:
        usar a ferramenta de busca do Google (google_search) para criar um plano sobre
        quais os pontos mais relevantes que poderiamos abordar em um post sobre
        cada um deles. Você tambêm deve usar o Google (google_search) para encontrar mais
        informações.
        Ao final, você irá escolher o tema mais relevante entre eles com base nas suas pesquisas
        e retornar esse tema, seus pontos mais relevantes, e plano com os assuntos a serem abordados
         no posto que será escrito posteriormente.
        """,
        description="Agente que planeja posts",
        tools=[google_search]
    )

    entrada_do_agente_planejador = f"Tópico:{topico}\nLançamentos buscados: {lancamentos_buscados}"
    # Executa o agente
    plano_do_post = call_agent(planejador, entrada_do_agente_planejador)
    return plano_do_post

######################################
# --- Agente 3: Redator do Post --- #
######################################
def agente_redator(topico, plano_de_post):
    redator = Agent(
        name="agente_redator",
        model=MODEL_NAME,
        instruction="""
            Você é um Redator Criativo especializado em criar posts virais para redes sociais.
            Você escreve posts para a empresa Alura, a maior escola online de tecnologia do Brasil.
            Utilize o tema fornecido no plano de post e os pontos mais relevantes fornecidos e, com base nisso,
            escreva um rascunho de post para Instagram sobre o tema indicado.
            O post deve ser engajador, informativo, com linguagem simples e incluir 2 a 4 hashtags no final.
            """,
        description="Agente redator de posts engajadores para Instagram"
    )
    entrada_do_agente_redator = f"Tópico: {topico}\nPlano de post: {plano_de_post}"
    # Executa o agente
    rascunho = call_agent(redator, entrada_do_agente_redator)
    return rascunho

##########################################
# --- Agente 4: Revisor de Qualidade --- #
##########################################
def agente_revisor(topico, rascunho_gerado):
    revisor = Agent(
        name="agente_revisor",
        model=MODEL_NAME,
        instruction="""
            Você é um Editor e Revisor de Conteúdo meticuloso, especializado em posts para redes sociais, com foco no Instagram.
            Por ter um público jovem, entre 18 e 30 anos, use um tom de escrita adequado.
            Revise o rascunho de post de Instagram abaixo sobre o tópico indicado, verificando clareza, concisão, correção e tom.
            Se o rascunho estiver bom, responda apenas 'O rascunho está ótimo e pronto para publicar!'.
            Caso haja problemas, aponte-os e sugira melhorias.
            """,
        description="Agente revisor de post para redes sociais."
    )
    entrada_do_agente_revisor = f"Tópico: {topico}\nRascunho: {rascunho_gerado}"
    # Executa o agente
    texto_revisado = call_agent(revisor, entrada_do_agente_revisor)
    return texto_revisado

@app.route('/')
def home():
    return render_template_string(HTML_TEMPLATE)

@app.route('/create_post', methods=['POST'])
def create_post():
    data = request.get_json()
    topic = data.get('topic')
    
    if not topic:
        return jsonify({'error': 'Tópico não fornecido'}), 400
    
    try:
        data_de_hoje = date.today().strftime("%d/%m/%Y")
        
        # Execute all agents
        lancamentos_buscados = agente_buscador(topic, data_de_hoje)
        plano_de_post = agente_planejador(topic, lancamentos_buscados)
        rascunho_de_post = agente_redator(topic, plano_de_post)
        post_final = agente_revisor(topic, rascunho_de_post)
        
        return jsonify({
            'Buscador': lancamentos_buscados,
            'Planejador': plano_de_post,
            'Redator': rascunho_de_post,
            'Revisor': post_final
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500

if __name__ == '__main__':
    app.run(debug=True, port=5000)