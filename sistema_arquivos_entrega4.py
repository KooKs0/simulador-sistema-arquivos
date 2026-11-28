
#!/usr/bin/env python3
"""
Simulador de Sistema de Arquivos - Entrega 4

Gerenciamento hibrido de memoria:
- Area reservada com alocacao contigua
- Area dinamica com paginacao
- Traducao de enderecos
- Page faults e swap
- Substituicao LRU e Segunda Chance
- Fragmentacao interna e externa
- Compactacao da memoria reservada

Integra as entregas anteriores no mesmo terminal.
"""

import math
import re
import shlex
from dataclasses import dataclass, field

from sistema_arquivos_entrega3 import (
    SistemaSeguro,
    executar as executar_anterior
)


PAGINA = 4096
KB = 1024
MB = 1024 * KB


class ErroMemoria(Exception):
    pass


def tamanho_bytes(texto):
    texto = str(texto).strip().upper()

    correspondencia = re.fullmatch(
        r"(\d+)(B|KB|MB)?", texto
    )

    if not correspondencia:
        raise ErroMemoria(
            "Tamanho invalido. Use 512KB, 4MB ou 1024B."
        )

    numero = int(correspondencia.group(1))
    unidade = correspondencia.group(2) or "B"

    multiplicadores = {
        "B": 1,
        "KB": KB,
        "MB": MB
    }

    resultado = numero * multiplicadores[unidade]

    if resultado <= 0:
        raise ErroMemoria(
            "O tamanho precisa ser maior que zero."
        )

    return resultado


def formato_memoria(valor):
    return f"{valor / MB:.2f} MB"


@dataclass
class Processo:
    pid: int
    nome: str
    tamanho: int
    tipo: str
    inicio: int = -1
    paginas: dict = field(default_factory=dict)
    referencias: int = 0
    faltas: int = 0


@dataclass
class EntradaPagina:
    presente: bool = False
    moldura: int = -1
    modificada: bool = False
    referencia: bool = False
    ultimo_acesso: int = 0


class GerenciadorMemoria:

    def __init__(
        self,
        ram_total=8 * MB,
        reservado=4 * MB,
        nucleo=1 * MB,
        algoritmo="LRU"
    ):
        if not (
            0 < nucleo < reservado < ram_total
        ):
            raise ValueError(
                "Configuracao de RAM invalida."
            )

        if (ram_total - reservado) % PAGINA:
            raise ValueError(
                "A area dinamica precisa ser multipla de 4 KB."
            )

        self.operacoes_relatorio = 0
        self.ram_total = ram_total
        self.reservado = reservado
        self.nucleo = nucleo

        self.total_molduras = (
            ram_total - reservado
        ) // PAGINA

        self.molduras = [
            None for _ in range(self.total_molduras)
        ]

        # Cada moldura guarda (PID, pagina logica).
        self.dados_ram = {}

        # Armazenamento secundario simulado.
        # Guarda o conteudo das paginas fora da RAM.
        self.swap = {}

        self.processos = {}
        self.proximo_pid = 101
        self.relogio = 0
        self.ponteiro_chance = 0

        self.algoritmo = "LRU"
        self.definir_algoritmo(algoritmo)

        self.acertos = 0
        self.page_faults = 0
        self.substituicoes = 0
        self.leituras_swap = 0
        self.escritas_swap = 0

    def definir_algoritmo(self, nome):
        nome = nome.upper().replace("-", "_")

        if nome in ("SECOND_CHANCE", "SEGUNDA_CHANCE"):
            nome = "SEGUNDA_CHANCE"

        if nome not in ("LRU", "SEGUNDA_CHANCE"):
            raise ErroMemoria(
                "Use LRU ou SEGUNDA_CHANCE."
            )

        self.algoritmo = nome

    def obter(self, nome):
        processo = self.processos.get(nome)

        if processo is None:
            raise ErroMemoria(
                f"Processo '{nome}' nao encontrado."
            )

        return processo

    def criticos(self):
        return sorted(
            (
                p for p in self.processos.values()
                if p.tipo == "critical"
            ),
            key=lambda p: p.inicio
        )

    def intervalos_livres(self):
        livres = []
        posicao = self.nucleo

        for processo in self.criticos():
            if processo.inicio > posicao:
                livres.append(
                    (posicao, processo.inicio)
                )

            posicao = processo.inicio + processo.tamanho

        if posicao < self.reservado:
            livres.append(
                (posicao, self.reservado)
            )

        return livres

    def criar_processo(self, nome, tamanho, tipo):
        if not nome or nome in self.processos:
            raise ErroMemoria(
                "Nome vazio ou processo ja existente."
            )

        tipo = tipo.lower()

        if tipo not in ("critical", "normal"):
            raise ErroMemoria(
                "O tipo deve ser critical ou normal."
            )

        inicio = -1
        paginas = {}

        if tipo == "critical":
            for comeco, fim in self.intervalos_livres():
                if fim - comeco >= tamanho:
                    inicio = comeco
                    break

            if inicio < 0:
                total_livre = sum(
                    fim - comeco
                    for comeco, fim in self.intervalos_livres()
                )

                if total_livre >= tamanho:
                    raise ErroMemoria(
                        "Falha por fragmentacao externa: "
                        "ha memoria livre, mas nao existe "
                        "um bloco contiguo suficiente. "
                        "Use memory_compact --reserved."
                    )

                raise ErroMemoria(
                    "Memoria reservada insuficiente."
                )

        else:
            quantidade = math.ceil(tamanho / PAGINA)

            # Apenas tabela de paginas e criada.
            # Molduras serao ocupadas sob demanda.
            paginas = {
                numero: EntradaPagina()
                for numero in range(quantidade)
            }

        processo = Processo(
            pid=self.proximo_pid,
            nome=nome,
            tamanho=tamanho,
            tipo=tipo,
            inicio=inicio,
            paginas=paginas
        )

        self.proximo_pid += 1
        self.processos[nome] = processo

        linhas = [
            f"Processo criado: {nome}",
            f"PID: {processo.pid}",
            f"Tipo: {tipo}",
            f"Tamanho: {tamanho} bytes"
        ]

        if tipo == "critical":
            linhas.append(
                "Alocacao contigua: "
                f"[{formato_memoria(inicio)} ate "
                f"{formato_memoria(inicio + tamanho)}]"
            )
        else:
            linhas.extend([
                f"Tamanho da pagina: {PAGINA} bytes",
                f"Paginas logicas: {len(paginas)}",
                "Alocacao por demanda: nenhuma "
                "moldura ocupada inicialmente.",
                f"Fragmentacao interna: "
                f"{quantidade * PAGINA - tamanho} bytes"
            ])

        return "\n".join(linhas)

    def terminar_processo(self, nome):
        processo = self.obter(nome)

        if processo.tipo == "normal":
            for numero, entrada in list(processo.paginas.items())[:12]:
                if entrada.presente:
                    moldura = entrada.moldura
                    self.molduras[moldura] = None
                    self.dados_ram.pop(moldura, None)

                self.swap.pop(
                    (processo.pid, numero),
                    None
                )

        del self.processos[nome]

        if processo.tipo == "critical":
            return (
                f"Processo critico '{nome}' encerrado.\n"
                f"Intervalo liberado: "
                f"[{formato_memoria(processo.inicio)} ate "
                f"{formato_memoria(processo.inicio + processo.tamanho)}]"
            )

        return (
            f"Processo normal '{nome}' encerrado.\n"
            "Molduras e paginas de swap liberadas."
        )

    def selecionar_vitima(self):
        ocupadas = [
            i for i, valor in enumerate(self.molduras)
            if valor is not None
        ]

        if not ocupadas:
            raise ErroMemoria(
                "Nao existem paginas para substituir."
            )

        if self.algoritmo == "LRU":
            return min(
                ocupadas,
                key=lambda indice: self._entrada_moldura(
                    indice
                ).ultimo_acesso
            )

        # Segunda Chance: algoritmo do relogio.
        while True:
            indice = self.ponteiro_chance
            self.ponteiro_chance = (
                self.ponteiro_chance + 1
            ) % self.total_molduras

            if self.molduras[indice] is None:
                return indice

            entrada = self._entrada_moldura(indice)

            if entrada.referencia:
                entrada.referencia = False
            else:
                return indice

    def _entrada_moldura(self, indice):
        pid, numero = self.molduras[indice]

        for processo in self.processos.values():
            if processo.pid == pid:
                return processo.paginas[numero]

        raise ErroMemoria(
            "Inconsistencia na tabela de paginas."
        )

    def _carregar_pagina(self, processo, numero):
        chave = (processo.pid, numero)

        # Cada pagina possui conteudo simulado.
        if chave in self.swap:
            dados = self.swap.pop(chave)
            self.leituras_swap += 1
            origem = "swap"
        else:
            dados = bytearray(PAGINA)
            origem = "pagina inicial zerada"

        livre = next(
            (
                i for i, valor in enumerate(self.molduras)
                if valor is None
            ),
            None
        )

        mensagens = [
            f"PAGE FAULT: pagina {numero} ausente da RAM."
        ]

        if livre is None:
            livre = self.selecionar_vitima()
            pid_antigo, pagina_antiga = (
                self.molduras[livre]
            )

            antigo = next(
                p for p in self.processos.values()
                if p.pid == pid_antigo
            )

            entrada_antiga = (
                antigo.paginas[pagina_antiga]
            )

            # Simula o envio da pagina removida
            # para a memoria secundaria.
            self.swap[
                (pid_antigo, pagina_antiga)
            ] = bytearray(self.dados_ram[livre])

            self.escritas_swap += 1
            self.substituicoes += 1

            entrada_antiga.presente = False
            entrada_antiga.moldura = -1
            entrada_antiga.referencia = False
            entrada_antiga.modificada = False

            mensagens.append(
                f"Substituicao {self.algoritmo}: "
                f"PID {pid_antigo}, pagina {pagina_antiga}, "
                f"moldura {livre}."
            )
            mensagens.append(
                "Pagina removida enviada ao swap."
            )
        else:
            mensagens.append(
                f"Moldura livre encontrada: {livre}."
            )

        self.molduras[livre] = chave
        self.dados_ram[livre] = dados

        entrada = processo.paginas[numero]
        entrada.presente = True
        entrada.moldura = livre
        entrada.modificada = False

        mensagens.append(
            f"Pagina {numero} carregada de {origem} "
            f"na moldura {livre}."
        )

        return mensagens

    def acessar(self, nome, numero, deslocamento=0,
               escrita=False):
        processo = self.obter(nome)

        if processo.tipo != "normal":
            raise ErroMemoria(
                "Processos criticos utilizam "
                "alocacao contigua, nao paginacao."
            )

        if numero not in processo.paginas:
            raise ErroMemoria(
                "Pagina logica inexistente."
            )

        if deslocamento < 0 or deslocamento >= PAGINA:
            raise ErroMemoria(
                "Deslocamento invalido."
            )

        endereco_logico = numero * PAGINA + deslocamento

        if endereco_logico >= processo.tamanho:
            raise ErroMemoria(
                "Endereco fora do espaco logico do processo."
            )

        entrada = processo.paginas[numero]
        mensagens = []

        if not entrada.presente:
            self.page_faults += 1
            processo.faltas += 1
            mensagens.extend(
                self._carregar_pagina(processo, numero)
            )
        else:
            self.acertos += 1
            mensagens.append(
                f"HIT: pagina {numero} presente na RAM."
            )

        self.relogio += 1
        processo.referencias += 1

        entrada.ultimo_acesso = self.relogio
        entrada.referencia = True

        if escrita:
            entrada.modificada = True

            # Altera um byte da pagina simulada.
            dados = self.dados_ram[entrada.moldura]
            dados[deslocamento] = (
                dados[deslocamento] + 1
            ) % 256

        endereco_fisico = (
            self.reservado
            + entrada.moldura * PAGINA
            + deslocamento
        )

        mensagens.extend([
            f"Processo: {nome} (PID {processo.pid})",
            f"Pagina logica: {numero}",
            f"Deslocamento: {deslocamento}",
            f"Moldura fisica dinamica: {entrada.moldura}",
            f"Endereco logico: {endereco_logico}",
            f"Endereco fisico na RAM: {endereco_fisico}",
            f"Operacao: {'ESCRITA' if escrita else 'LEITURA'}"
        ])

        return "\n".join(mensagens)

    def executar_passo(self, nome, instrucao):
        # Aceita, por exemplo:
        # LOAD_DATA Pagina 2
        # STORE_DATA Pagina 2
        correspondencia = re.search(
            r"(?:pagina|page)\s*(\d+)",
            instrucao,
            flags=re.IGNORECASE
        )

        if not correspondencia:
            raise ErroMemoria(
                "Instrucao invalida. Exemplo: "
                "'LOAD_DATA Pagina 2'."
            )

        numero = int(correspondencia.group(1))
        escrita = instrucao.upper().startswith(
            ("STORE", "WRITE")
        )

        return self.acessar(
            nome, numero, escrita=escrita
        )

    def mapa_reservado(self):
        linhas = [
            "MAPA DA AREA RESERVADA",
            f"Total: {formato_memoria(self.reservado)}",
            (
                f"[0.00 MB ate {formato_memoria(self.nucleo)}] "
                "Nucleo Base do SO [OCUPADO]"
            )
        ]

        eventos = []

        for processo in self.criticos():
            eventos.append((
                processo.inicio,
                processo.inicio + processo.tamanho,
                processo.nome,
                "OCUPADO"
            ))

        for numero, (inicio, fim) in enumerate(
            self.intervalos_livres(), 1
        ):
            eventos.append((
                inicio, fim,
                f"Fragmento livre {numero}",
                "LIVRE"
            ))

        for inicio, fim, nome, estado in sorted(eventos):
            linhas.append(
                f"[{formato_memoria(inicio)} ate "
                f"{formato_memoria(fim)}] "
                f"{nome} ({(fim - inicio) // KB} KB) "
                f"[{estado}]"
            )

        livres = self.intervalos_livres()
        total = sum(fim - inicio for inicio, fim in livres)
        maior = max(
            (fim - inicio for inicio, fim in livres),
            default=0
        )

        linhas.extend([
            "",
            "FRAGMENTACAO EXTERNA",
            f"Memoria livre: {total // KB} KB",
            f"Maior bloco contiguo: {maior // KB} KB",
            f"Fragmentos livres: {len(livres)}",
            (
                "Fragmentacao externa: SIM"
                if len(livres) > 1
                else "Fragmentacao externa: NAO"
            )
        ])

        return "\n".join(linhas)

    def compactar(self):
        posicao = self.nucleo
        movimentos = []

        for processo in self.criticos():
            antigo = processo.inicio

            if antigo != posicao:
                movimentos.append(
                    f"{processo.nome}: "
                    f"{formato_memoria(antigo)} -> "
                    f"{formato_memoria(posicao)}"
                )

            processo.inicio = posicao
            posicao += processo.tamanho

        if not movimentos:
            resultado = "Nenhum processo precisou ser movido."
        else:
            resultado = "\n".join(movimentos)

        return (
            "COMPACTACAO DA AREA RESERVADA\n"
            + resultado + "\n\n"
            + self.mapa_reservado()
        )

    def fragmentacao_interna(self):
        linhas = ["FRAGMENTACAO INTERNA"]

        total = 0

        for processo in self.processos.values():
            if processo.tipo != "normal":
                continue

            quantidade = len(processo.paginas)
            desperdicio = (
                quantidade * PAGINA - processo.tamanho
            )
            total += desperdicio

            linhas.append(
                f"{processo.nome}: "
                f"{quantidade} paginas, "
                f"{desperdicio} bytes desperdicados (ate 12 paginas exibidas)"
            )

            for numero in range(min(quantidade, 12)):
                usados = min(
                    PAGINA,
                    max(
                        0,
                        processo.tamanho - numero * PAGINA
                    )
                )

                linhas.append(
                    f"  Pagina {numero}: "
                    f"{usados}/{PAGINA} bytes "
                    f"({100 * usados / PAGINA:.1f}%)"
                )

        linhas.append(
            f"Fragmentacao interna total: {total} bytes"
        )

        return "\n".join(linhas)

    def mapa_virtual(self):
        ocupadas = sum(
            valor is not None
            for valor in self.molduras
        )

        linhas = [
            "MEMORIA DINAMICA / VIRTUAL",
            f"Area dinamica: "
            f"{formato_memoria(self.ram_total - self.reservado)}",
            f"Tamanho da pagina: {PAGINA} bytes",
            f"Molduras totais: {self.total_molduras}",
            f"Molduras ocupadas: {ocupadas}",
            f"Molduras livres: "
            f"{self.total_molduras - ocupadas}",
            f"Paginas no swap: {len(self.swap)}",
            f"Algoritmo: {self.algoritmo}",
            f"Hits: {self.acertos}",
            f"Page faults: {self.page_faults}",
            f"Substituicoes: {self.substituicoes}",
            f"Leituras do swap: {self.leituras_swap}",
            f"Escritas no swap: {self.escritas_swap}",
            "",
            "TABELAS DE PAGINAS"
        ]

        for processo in self.processos.values():
            if processo.tipo != "normal":
                continue

            linhas.append(
                f"{processo.nome} (PID {processo.pid}) - {len(processo.paginas)} paginas (ate 12 exibidas)"
            )

            for numero, entrada in list(processo.paginas.items())[:12]:
                if entrada.presente:
                    estado = (
                        f"RAM - moldura {entrada.moldura}"
                    )
                elif (processo.pid, numero) in self.swap:
                    estado = "SWAP"
                else:
                    estado = "NAO CARREGADA"

                linhas.append(
                    f"  Pagina {numero}: {estado}"
                )

        return "\n".join(linhas)

    def status(self, regiao="all"):
        if regiao == "reserved":
            return self.mapa_reservado()

        if regiao == "virtual":
            return (
                self.mapa_virtual()
                + "\n\n"
                + self.fragmentacao_interna()
            )

        if regiao != "all":
            raise ErroMemoria(
                "Use --reserved ou --virtual."
            )

        return (
            f"RAM TOTAL: {formato_memoria(self.ram_total)}\n\n"
            + self.mapa_reservado()
            + "\n\n"
            + self.mapa_virtual()
            + "\n\n"
            + self.fragmentacao_interna()
        )


AJUDA_MEMORIA = """
ENTREGA 4 - GERENCIAMENTO DE MEMORIA

create_process --name NOME --size TAM --type critical
create_process --name NOME --size TAM --type normal

terminate_process --name NOME

memory_status
memory_status --reserved
memory_status --virtual

memory_compact --reserved

translate_address --process NOME --page NUMERO
translate_address --process NOME --page NUMERO --offset BYTES

execute_step --process NOME --instruction "LOAD_DATA Pagina 2"
execute_step --process NOME --instruction "STORE_DATA Pagina 2"

page_algorithm LRU
page_algorithm SEGUNDA_CHANCE

memory_help

Os comandos das entregas anteriores continuam disponiveis.
Digite help para consultar os comandos gerais.
"""


def opcao(argumentos, nome, obrigatoria=True):
    if nome not in argumentos:
        if obrigatoria:
            raise ErroMemoria(
                f"Falta o argumento {nome}."
            )
        return None

    indice = argumentos.index(nome)

    if indice + 1 >= len(argumentos):
        raise ErroMemoria(
            f"Falta o valor de {nome}."
        )

    return argumentos[indice + 1]


def executar_quarta(sistema, memoria, linha):
    comando = ""
    try:
        args = shlex.split(linha)

        if not args:
            return True

        comando = args[0].lower()

        if comando == "memory_help":
            print(AJUDA_MEMORIA)
            return True

        if comando == "help":
            print(AJUDA_MEMORIA)
            print()
            return executar_anterior(sistema, linha)

        comandos_memoria = {
            "create_process",
            "terminate_process",
            "memory_status",
            "memory_compact",
            "translate_address",
            "execute_step",
            "page_algorithm"
        }

        if comando not in comandos_memoria:
            return executar_anterior(sistema, linha)

        # As operacoes de gerenciamento de memoria
        # sao restritas ao administrador.
        sistema.exigir_root()

        if comando == "create_process":
            nome = opcao(args, "--name")
            tamanho = tamanho_bytes(
                opcao(args, "--size")
            )
            tipo = opcao(args, "--type")

            print(
                memoria.criar_processo(
                    nome, tamanho, tipo
                )
            )

        elif comando == "terminate_process":
            nome = opcao(args, "--name")

            print(
                memoria.terminar_processo(nome)
            )

        elif comando == "memory_status":
            if len(args) == 1:
                regiao = "all"
            elif args == ["memory_status", "--reserved"]:
                regiao = "reserved"
            elif args == ["memory_status", "--virtual"]:
                regiao = "virtual"
            else:
                raise ErroMemoria(
                    "Uso: memory_status "
                    "[--reserved|--virtual]"
                )

            print(memoria.status(regiao))

        elif comando == "memory_compact":
            if args != [
                "memory_compact", "--reserved"
            ]:
                raise ErroMemoria(
                    "Uso: memory_compact --reserved"
                )

            print(memoria.compactar())

        elif comando == "translate_address":
            nome = opcao(args, "--process")

            try:
                pagina = int(
                    opcao(args, "--page")
                )

                deslocamento = int(
                    opcao(
                        args, "--offset",
                        obrigatoria=False
                    ) or "0"
                )
            except ValueError as erro:
                raise ErroMemoria(
                    "Pagina e deslocamento devem ser numeros."
                ) from erro

            print(
                memoria.acessar(
                    nome, pagina, deslocamento
                )
            )

        elif comando == "execute_step":
            nome = opcao(args, "--process")
            instrucao = opcao(
                args, "--instruction"
            )

            print(
                memoria.executar_passo(
                    nome, instrucao
                )
            )

        elif comando == "page_algorithm":
            if len(args) != 2:
                raise ErroMemoria(
                    "Uso: page_algorithm "
                    "LRU|SEGUNDA_CHANCE"
                )

            memoria.definir_algoritmo(args[1])

            print(
                f"Algoritmo ativo: {memoria.algoritmo}"
            )

    except ErroMemoria as erro:
        print(f"Erro de memoria: {erro}")

    except Exception as erro:
        # Mantem o terminal interativo ativo
        # quando ocorre um erro inesperado.
        print(
            f"Erro durante a operacao: {erro}"
        )

    if comando in {"create_process", "terminate_process", "memory_compact", "translate_address", "execute_step"}:
        memoria.operacoes_relatorio = getattr(memoria, "operacoes_relatorio", 0) + 1
        if memoria.operacoes_relatorio % 5 == 0:
            print("[RELATORIO PERIODICO - 5 OPERACOES]")
            print(memoria.mapa_reservado())
            print(memoria.fragmentacao_interna())
    return True


def iniciar():
    sistema = SistemaSeguro()

    memoria = GerenciadorMemoria(
        ram_total=8 * MB,
        reservado=4 * MB,
        nucleo=1 * MB,
        algoritmo="LRU"
    )

    print(
        "Simulador de Sistema de Arquivos - Entrega 4"
    )
    print(
        "Memoria hibrida: alocacao contigua e paginacao"
    )
    print(
        "RAM: 8 MB | Reservada: 4 MB | Dinamica: 4 MB"
    )
    print(
        "Pagina: 4 KB | Algoritmo inicial: LRU"
    )
    print(
        "Digite memory_help para consultar os novos comandos."
    )
    print(
        "Login inicial: login root root123"
    )

    while True:
        try:
            usuario = (
                sistema.usuario_atual or "sem-login"
            )

            linha = input(
                f"{usuario}:{sistema.pwd()} $ "
            )

        except (EOFError, KeyboardInterrupt):
            print("\nSimulador encerrado.")
            break

        if not executar_quarta(
            sistema, memoria, linha
        ):
            print("Simulador encerrado.")
            break


if __name__ == "__main__":
    iniciar()
