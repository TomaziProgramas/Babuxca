"""Teste rápido dos filtros do revisor, da conferência dos exercícios de escolha e da troca de pergunta repetida
(sem Qwen e sem Neo4j: 1 segundo).

Cada caso dá a frase do aluno, os erros que o Qwen poderia devolver e a frase corrigida dele, e diz o que deve
sobrar depois dos filtros. Rode depois de mexer em professora/tutor.py ou professora/morfologia.py:
    python avaliacao/testar_filtros.py
"""
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.stdout.reconfigure(encoding="utf-8")
import professora.tutor as tutor  # noqa: E402
from professora import morfologia  # noqa: E402
from professora.tutor import Professora, _perguntas_feitas  # noqa: E402


def erro(trecho: str, correcao: str) -> dict:
    return {"trecho": trecho, "correcao": correcao, "explicacao": "...", "topico": "outro"}


# (frase do aluno, erros do Qwen, frase corrigida do Qwen, [(trecho, correção) que devem sobrar])
CASOS = [
    # correção pela metade: a frase corrigida completa
    ("Мы говорили про наша поездка.", [erro("наша", "нашу")], "Мы говорили про нашу поездку.",
     [("наша поездка", "нашу поездку")]),
    ("Мы говорили про наша поездка.", [erro("поездка", "поездку"), erro("наша", "нашу")],
     "Мы говорили про нашу поездку.", [("наша поездка", "нашу поездку")]),
    ("Я вижу красивая девушка.", [erro("девушка", "девушку")], "Я вижу красивую девушку.",
     [("красивая девушка", "красивую девушку")]),
    # dois erros separados continuam separados
    ("Я вчера читаю книга.", [erro("читаю", "читал"), erro("книга", "книгу")], "Я вчера читал книгу.",
     [("читаю", "читал"), ("книга", "книгу")]),
    # corrigir um erro faz aparecer outro que já estava lá: a correção não é descartada
    ("Мой друзья живёт в Москве.", [erro("Мой", "Мои")], "Мои друзья живёт в Москве.", [("Мой", "Мои")]),
    ("Мой друзья живёт в Москве.", [erro("Мой", "Мои"), erro("живёт", "живут")], "Мои друзья живут в Москве.",
     [("Мой", "Мои"), ("живёт", "живут")]),
    # a correção do Qwen não resolve a pista do verificador: vale a da pista
    ("Я не имею машины.", [erro("имею машины", "имею машину")], "Я не имею машины.",
     [("Я не имею машины", "У меня нет машины")]),
    ("Я не имею машины.", [erro("Я не имею машины", "У меня нет машины")], "У меня нет машины.",
     [("Я не имею машины", "У меня нет машины")]),
    # adjetivo depois de preposição: sem alarme falso, a correção certa fica
    ("Ты можешь помочь мне с домашней заданием?", [erro("домашней", "домашним")],
     "Ты можешь помочь мне с домашним заданием?", [("домашней", "домашним")]),
    ("Я говорю на русский.", [erro("на русский", "по-русски")], "Я говорю по-русски.",
     [("на русский", "по-русски")]),
    # duas correções certas, uma para cada pista: nenhuma pode ser trocada pela pista da outra
    ("У меня нет сестра и брат.", [erro("нет сестра", "нет сестры"), erro("нет брат", "нет брата")],
     "У меня нет сестры и брата.", [("нет сестра", "нет сестры"), ("брат", "брата")]),
    # o Qwen corrigiu брат e deixou сестра no mesmo trecho: a pista completa a correção
    ("У меня нет сестра и брат.", [erro("нет сестра и брат", "нет сестра и брата")], "У меня нет сестра и брата.",
     [("нет сестра и брат", "нет сестры и брата")]),
    # correções erradas que continuam barradas
    ("Я думаю о тебе.", [erro("тебе", "тебя")], "Я думаю о тебя.", []),
    ("Мои друзья живут в Москве.", [erro("друзья", "друг")], "Мои друг живут в Москве.", []),
    ("Я живу в Москве.", [erro("Москве", "Москва")], "Я живу в Москва.", []),
    ("Я еду на автобусе.", [erro("еду", "езжу")], "Я езжу на автобусе.", []),
]

# decalque que o Qwen deixou passar ("não há erro gramatical"): a pista de uso vira erro
# (frase do aluno, erros que o Qwen achou, [(trecho, correção) acrescentados])
DE_USO = [
    ("Я не имею машины.", [], [("Я не имею машины", "У меня нет машины")]),
    ("Я имею собаку.", [], [("Я имею собаку", "У меня есть собака")]),
    ("Я не имею машины.", [erro("Я не имею машины", "У меня нет машины")], []),  # o Qwen já apontou
    ("Я имею в виду другое.", [], []),
]

# exercícios de escolha da aula, decididos pelo verificador (aqui sem Qwen: o que só ele decidiria fica sem erro)
# (fala da professora, respostas do aluno, erros do revisor, [(trecho, correção) acrescentados])
ESCOLHAS = [
    ("Exercícios:\n1. Escolha: ___ дом (мой / моя).\n2. Escolha: ___ книга (мой / моя).\n"
     "3. Escolha: ___ папа (мой / моя).", "1. мой дом 2. моя книга 3. моя папа", [], [("моя", "мой")]),
    ("**Exercícios:**\n\n**1.** Каждый день я ___ (читаю / прочитаю) газету.\n*(Todo dia eu leio o jornal.)*\n\n"
     "**2.** Сейчас я [иду / хожу] в магазин.", "1) Прочитаю\n2) иду", [], [("Прочитаю", "Читаю")]),
    # a lista numerada da explicação não é exercício: vale a dos exercícios, que vem depois
    ("Regras:\n1. Hábito (читаю / делаю): imperfectivo.\n\nExercícios:\n1. Traduza: Eu leio todo dia.\n"
     "2. Escolha: ___ книга (мой / моя).", "1. Я читаю каждый день. 2. моя книга", [], []),
    # o revisor já apontou: não repete
    ("1. Escolha: ___ папа (мой / моя).", "1. моя папа", [erro("моя папа", "мой папа")], []),
    # só o Qwen decidiria (писал / написал): sem ele, nada é acrescentado
    ("1. Escolha: Вчера я ___ письмо (писал / написал).", "1. Вчера я писал письмо.", [], []),
]

# (falas anteriores da Анна, resposta nova, resposta depois de tirar a pergunta repetida)
REPETIDAS = [
    (["Привет, Лукас! Ты из Бразилии?\n*Oi, Lucas! Você é do Brasil?*"],
     "Тебя зовут Лукас. Ты из Бразилии?\n*Seu nome é Lucas. Você é do Brasil?*",
     "Тебя зовут Лукас.\n*Seu nome é Lucas.*"),
    (["Привет, Лукас! Ты из Бразилии?\n*Oi, Lucas! Você é do Brasil?*"],
     "Тебя зовут Лукас.\n*Seu nome é Lucas.*\n\n**Ты из Бразилии?**\n*Você é do Brasil?*",
     "Тебя зовут Лукас.\n*Seu nome é Lucas.*"),
    (["Здорово! А ты?\n*Legal! E você?*"],
     "Тебя зовут Лукас. *Seu nome é Lucas.* А ты? *E você?*",
     "Тебя зовут Лукас. *Seu nome é Lucas.*"),
    # pergunta nova: nada muda
    (["Привет, Лукас! Ты из Бразилии?\n*Oi, Lucas! Você é do Brasil?*"],
     "Тебя зовут Лукас. Ты любишь футбол?\n*Seu nome é Lucas. Você gosta de futebol?*",
     "Тебя зовут Лукас. Ты любишь футбол?\n*Seu nome é Lucas. Você gosta de futebol?*"),
]


def main() -> int:
    falhas = 0
    for frase, erros, corrigida, esperado in CASOS:
        obtido = [(e["trecho"], e["correcao"]) for e in Professora._filtrar_erros(erros, frase, corrigida)]
        if obtido != esperado:
            falhas += 1
            print(f"✗ {frase} {[(e['trecho'], e['correcao']) for e in erros]}\n   esperado {esperado}\n   obtido   {obtido}")
    for frase, erros, esperado in DE_USO:
        pistas = morfologia.suspeitas(frase) + morfologia.sugestoes_grafia(frase)
        obtido = [(e["trecho"], e["correcao"]) for e in Professora._erros_de_uso(frase, erros, pistas)]
        if obtido != esperado:
            falhas += 1
            print(f"✗ uso em {frase}\n   esperado {esperado}\n   obtido   {obtido}")

    def sem_qwen(*_, **__):
        raise RuntimeError("teste sem Qwen")
    tutor.llm.analisar_json = sem_qwen
    falsa = SimpleNamespace(topicos={})
    falsa.opcao_certa = lambda ex, topico=None: Professora.opcao_certa(falsa, ex, topico)
    for anterior, resposta, erros, esperado in ESCOLHAS:
        obtido = [(e["trecho"], e["correcao"]) for e in Professora.conferir_escolhas(falsa, resposta, anterior,
                                                                                     None, erros)]
        if obtido != esperado:
            falhas += 1
            print(f"✗ escolha em {resposta!r}\n   esperado {esperado}\n   obtido   {obtido}")
    for anteriores, resposta, esperado in REPETIDAS:
        historico = [{"role": "assistant", "content": a} for a in anteriores]
        falsa = SimpleNamespace(_feitas={"m": _perguntas_feitas(historico, minimo=1)})
        obtido = Professora.sem_pergunta_repetida(falsa, "m", resposta, "conversa")
        if obtido != esperado:
            falhas += 1
            print(f"✗ pergunta repetida em {resposta!r}\n   esperado {esperado!r}\n   obtido   {obtido!r}")
    total = len(CASOS) + len(DE_USO) + len(ESCOLHAS) + len(REPETIDAS)
    print(f"Filtros do revisor, exercícios de escolha e pergunta repetida: {total - falhas}/{total}")
    return 1 if falhas else 0


if __name__ == "__main__":
    sys.exit(main())
