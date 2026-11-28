
#!/usr/bin/env python3
"""
Simulador de Sistema de Arquivos - Entrega 5

Gerenciamento de processos e escalonamento:
- Integracao com as entregas anteriores
- Ciclo de vida dos processos
- Syscalls agendadas e aleatorias
- Referencias a memoria virtual
- Exclusao mutua e threads
- Escalonamento por prioridade e Round-Robin
- Metricas de desempenho
"""

import re
import shlex
import random

from collections import deque
from dataclasses import dataclass, field

from sistema_arquivos_entrega3 import SistemaSeguro

from sistema_arquivos_entrega4 import (
    GerenciadorMemoria,
    executar_quarta,
    tamanho_bytes,
    ErroMemoria,
    KB,
    MB,
    PAGINA
)


NOVO = "NOVO"
PRONTO = "PRONTO"
EXECUTANDO = "EXECUTANDO"
BLOQUEADO = "BLOQUEADO"
CONCLUIDO = "CONCLUIDO"


class ErroProcesso(Exception):
    pass


def tempo_ms(valor):
    texto = str(valor).strip().lower()

    resultado = re.fullmatch(
        r"(\d+)(?:ms)?", texto
    )

    if not resultado:
        raise ErroProcesso(
            "Tempo invalido. Exemplo: 5ms."
        )

    return int(resultado.group(1))


@dataclass
class Syscall:
    nome: str
    instante: int
    duracao: int
    executada: bool = False


@dataclass
class ProcessoCPU:
    pid: int
    nome: str
    burst: int
    prioridade: int
    tipo: str
    tamanho: int
    chegada: int

    estado: str = NOVO
    restante: int = 0
    executado: int = 0
    espera: int = 0
    bloqueado: int = 0

    primeiro_acesso: int = -1
    conclusao: int = -1
    desbloqueio: int = -1

    syscalls: list = field(default_factory=list)

    referencias: int = 0
    hits: int = 0
    page_faults: int = 0

    motivo_bloqueio: str = ""


@dataclass
class ThreadSimulada:
    nome: str
    processo: str
    estado: str = PRONTO
    mutex_aguardado: str = ""


@dataclass
class Mutex:
    nome: str
    proprietario: object = None
    fila: deque = field(default_factory=deque)


class EscalonadorCPU:

    def __init__(self, memoria, quantum=2, sistema=None):
        self.sistema = sistema
        self.intervalo_relatorio = 5
        self.eventos_mutex = {}
        self.cursor_thread = {}
        self.memoria = memoria
        self.quantum = quantum

        self.tempo = 0
        self.tempo_ocupado = 0
        self.tempo_ocioso = 0

        self.processos = {}
        self.filas = {}

        self.atual = None
        self.quantum_usado = 0

        self.ultimo_pid = None
        self.trocas_contexto = 0

        self.threads = {}
        self.mutexes = {}

        self.historico = []
        self.aleatorio = random.Random(42)

    def obter_processo(self, nome):
        if nome not in self.processos:
            raise ErroProcesso(
                f"Processo '{nome}' nao encontrado."
            )

        return self.processos[nome]

    def mudar_estado(self, processo, novo_estado):
        anterior = processo.estado
        processo.estado = novo_estado

        print(
            f"[t={self.tempo}ms] "
            f"PID {processo.pid}: "
            f"{anterior} -> {novo_estado}"
        )

    def enfileirar(self, processo):
        fila = self.filas.setdefault(
            processo.prioridade, deque()
        )

        if processo.nome not in fila:
            fila.append(processo.nome)

        self.mudar_estado(processo, PRONTO)

    def interpretar_syscall(self, texto, burst):
        if not texto:
            return []

        if texto.lower() == "random":
            if burst <= 1:
                return []

            instante = self.aleatorio.randint(
                1, burst - 1
            )

            duracao = self.aleatorio.randint(2, 5)

            return [
                Syscall(
                    "random_io",
                    instante,
                    duracao
                )
            ]

        resultado = []

        # Permite mais de uma syscall separada por ;
        for item in texto.split(";"):
            correspondencia = re.fullmatch(
                r"\s*([\w_]+)\s+at\s+"
                r"(\d+)ms\s*"
                r"\(duration:\s*(\d+)ms\)\s*",
                item,
                flags=re.IGNORECASE
            )

            if not correspondencia:
                raise ErroProcesso(
                    "Syscall invalida. Exemplo: "
                    "read_disk at 3ms (duration: 4ms)"
                )

            nome = correspondencia.group(1)
            instante = int(correspondencia.group(2))
            duracao = int(correspondencia.group(3))

            if instante <= 0 or instante >= burst:
                raise ErroProcesso(
                    "A syscall deve ocorrer antes "
                    "do termino do burst."
                )

            if duracao <= 0:
                raise ErroProcesso(
                    "Duracao de I/O deve ser positiva."
                )

            if any(
                s.instante == instante
                for s in resultado
            ):
                raise ErroProcesso(
                    "Duas syscalls no mesmo instante."
                )

            resultado.append(
                Syscall(nome, instante, duracao)
            )

        return sorted(
            resultado,
            key=lambda s: s.instante
        )

    def criar_processo(
        self,
        nome,
        burst,
        prioridade=1,
        tipo="normal",
        tamanho=32 * KB,
        syscall=None
    ):
        if not nome or nome in self.processos:
            raise ErroProcesso(
                "Nome vazio ou processo existente."
            )

        if burst <= 0:
            raise ErroProcesso(
                "Burst deve ser maior que zero."
            )

        if prioridade <= 0:
            raise ErroProcesso(
                "Prioridade deve ser maior que zero."
            )

        tipo = tipo.lower()

        syscalls = self.interpretar_syscall(
            syscall, burst
        )

        # Alocacao realizada pela quarta entrega.
        mensagem = self.memoria.criar_processo(
            nome, tamanho, tipo
        )

        processo_memoria = self.memoria.obter(nome)

        processo = ProcessoCPU(
            pid=processo_memoria.pid,
            nome=nome,
            burst=burst,
            prioridade=prioridade,
            tipo=tipo,
            tamanho=tamanho,
            chegada=self.tempo,
            restante=burst,
            syscalls=syscalls
        )

        self.processos[nome] = processo

        print("\n[CRIACAO DE PROCESSO]")
        print(mensagem)
        print(f"Burst: {burst}ms")
        print(f"Prioridade: {prioridade}")
        print(f"Chegada: {self.tempo}ms")
        print(f"Estado inicial: {NOVO}")

        if syscall and syscall.lower() == "random":
            print("Evento aleatorio habilitado.")

        for evento in syscalls:
            print(
                f"Syscall: {evento.nome} "
                f"em {evento.instante}ms de CPU "
                f"(duracao: {evento.duracao}ms)"
            )

        self.enfileirar(processo)

    def remover_da_fila(self, nome):
        for fila in self.filas.values():
            if nome in fila:
                fila.remove(nome)

    def prioridade_disponivel(self):
        prioridades = [
            prioridade
            for prioridade, fila in self.filas.items()
            if fila
        ]

        if not prioridades:
            return None

        return min(prioridades)

    def selecionar(self):
        prioridade = self.prioridade_disponivel()

        if prioridade is None:
            return None

        nome = self.filas[prioridade].popleft()
        processo = self.processos[nome]

        if (
            self.ultimo_pid is not None
            and self.ultimo_pid != processo.pid
        ):
            self.trocas_contexto += 1

        self.ultimo_pid = processo.pid
        self.atual = processo
        self.quantum_usado = 0

        if processo.primeiro_acesso == -1:
            processo.primeiro_acesso = self.tempo

        self.mudar_estado(
            processo, EXECUTANDO
        )

        return processo

    def verificar_desbloqueios(self):
        for processo in self.processos.values():
            if (
                processo.estado == BLOQUEADO
                and processo.motivo_bloqueio == "IO"
                and processo.desbloqueio <= self.tempo
            ):
                print(
                    f"[t={self.tempo}ms] "
                    f"I/O concluida: {processo.nome}"
                )

                processo.desbloqueio = -1
                processo.motivo_bloqueio = ""

                self.enfileirar(processo)

    def referencia_memoria(self, processo):
        if processo.tipo == "critical":
            print(
                "Memoria: acesso a area reservada "
                "(sem paginacao)."
            )
            return

        p_memoria = self.memoria.obter(
            processo.nome
        )

        quantidade = len(p_memoria.paginas)

        pagina = self.aleatorio.randrange(
            quantidade
        )

        faltas_antes = self.memoria.page_faults

        mensagem = self.memoria.acessar(
            processo.nome, pagina
        )

        processo.referencias += 1

        entrada = p_memoria.paginas[pagina]

        if self.memoria.page_faults > faltas_antes:
            processo.page_faults += 1
            estado = "PAGE FAULT"

            for linha in mensagem.splitlines():
                if (
                    "Substituicao" in linha
                    or "swap" in linha.lower()
                ):
                    print(linha)

        else:
            processo.hits += 1
            estado = "HIT"

        print(
            f"Memoria: pagina {pagina} -> "
            f"moldura {entrada.moldura} "
            f"[{estado}]"
        )

        print(
            f"Contador de ultimo acesso: "
            f"{entrada.ultimo_acesso}"
        )

    def verificar_syscall(self, processo):
        for evento in processo.syscalls:
            if (
                not evento.executada
                and processo.executado
                == evento.instante
            ):
                evento.executada = True
                if self.sistema is not None and ("disk" in evento.nome.lower() or evento.nome == "random_io"):
                    raid = self.sistema.raid
                    disco = next(i for i in range(raid.quantidade_discos) if i != raid.disco_com_falha)
                    self.sistema.escalonador.adicionar(disco, processo.pid % raid.quantidade_faixas, "syscall simulada: " + evento.nome)
                    self.sistema.escalonador.executar_fila()

                processo.desbloqueio = (
                    self.tempo + evento.duracao
                )

                processo.motivo_bloqueio = "IO"

                print(
                    f"[SYSCALL] {evento.nome}: "
                    f"{processo.nome}"
                )

                self.mudar_estado(
                    processo, BLOQUEADO
                )

                print(
                    f"Retorno previsto: "
                    f"t={processo.desbloqueio}ms"
                )

                self.atual = None
                self.quantum_usado = 0

                return True

        return False

    def concluir(self, processo):
        processo.conclusao = self.tempo

        self.mudar_estado(
            processo, CONCLUIDO
        )

        self.memoria.terminar_processo(
            processo.nome
        )

        self.liberar_recursos_threads(
            processo.nome
        )

        self.atual = None
        self.quantum_usado = 0

        print(
            f"Processo {processo.nome} concluido. "
            "Memoria liberada."
        )

    def contar_tempos(self):
        for processo in self.processos.values():
            if processo.estado == PRONTO:
                processo.espera += 1

            elif processo.estado == BLOQUEADO:
                processo.bloqueado += 1

    def agendar_mutex(self, processo, thread, mutex, instante, acao):
        p = self.obter_processo(processo)
        self.obter_thread_mutex(processo, thread, mutex)
        if acao not in ("lock", "unlock") or not 0 <= instante < p.burst or instante < p.executado or p.estado == CONCLUIDO:
            raise ErroProcesso("Evento invalido ou instante ja ultrapassado.")
        chave = (processo, thread)
        eventos = self.eventos_mutex.setdefault(chave, [])
        eventos.append((instante, acao, mutex))
        eventos.sort(key=lambda e: e[0])

    def escolher_thread(self, p):
        threads = [t for t in self.threads.values() if t.processo == p.nome]
        if not threads:
            return True
        inicio = self.cursor_thread.get(p.nome, 0)
        for i in range(len(threads)):
            idx = (inicio + i) % len(threads)
            t = threads[idx]
            if t.estado != PRONTO:
                continue
            eventos = self.eventos_mutex.get((p.nome, t.nome), [])
            while eventos and eventos[0][0] <= p.executado:
                _, acao, mutex = eventos.pop(0)
                if acao == "lock":
                    self.adquirir_mutex(p.nome, t.nome, mutex)
                else:
                    self.liberar_mutex(p.nome, t.nome, mutex)
                if t.estado == BLOQUEADO:
                    break
            if t.estado == PRONTO:
                self.cursor_thread[p.nome] = (idx + 1) % len(threads)
                print(f"Thread em execucao: {t.nome}")
                return True
        p.motivo_bloqueio = "MUTEX"
        self.mudar_estado(p, BLOQUEADO)
        self.atual = None
        self.quantum_usado = 0
        return False

    def relatorio_periodico(self):
        if self.intervalo_relatorio and self.tempo % self.intervalo_relatorio == 0:
            print("\n[RELATORIO PERIODICO DE FRAGMENTACAO]")
            print(self.memoria.mapa_reservado())
            print(self.memoria.fragmentacao_interna())

    def passo(self):
        self.verificar_desbloqueios()

        # Preempcao se houver prioridade superior.
        prioridade = self.prioridade_disponivel()

        if (
            self.atual is not None
            and prioridade is not None
            and prioridade < self.atual.prioridade
        ):
            print(
                "Preempcao por prioridade superior."
            )

            self.enfileirar(self.atual)
            self.atual = None
            self.quantum_usado = 0

        if self.atual is None:
            self.selecionar()
        while self.atual is not None and not self.escolher_thread(self.atual):
            self.selecionar()

        inicio = self.tempo

        if self.atual is None:
            self.contar_tempos()

            self.tempo += 1
            self.tempo_ocioso += 1

            self.historico.append(
                (inicio, self.tempo, "OCIOSA")
            )

            print(
                f"[{inicio}-{self.tempo}ms] "
                "CPU OCIOSA"
            )

            self.verificar_desbloqueios()
            self.relatorio_periodico()
            return

        processo = self.atual

        self.contar_tempos()

        self.tempo += 1
        self.tempo_ocupado += 1

        processo.executado += 1
        processo.restante -= 1

        self.quantum_usado += 1

        self.historico.append(
            (inicio, self.tempo, processo.nome)
        )

        print(
            f"\n--- STEP t={self.tempo}ms "
            f"| PID {processo.pid} "
            f"| {processo.nome} ---"
        )

        self.referencia_memoria(processo)

        print(
            f"Burst restante: "
            f"{processo.restante}ms"
        )

        if processo.restante == 0:
            self.concluir(processo)

        elif self.verificar_syscall(processo):
            pass

        elif self.quantum_usado >= self.quantum:
            print("Quantum expirado.")

            self.enfileirar(processo)
            self.atual = None
            self.quantum_usado = 0

        self.verificar_desbloqueios()
        self.relatorio_periodico()

    def existem_pendentes(self):
        return any(
            p.estado != CONCLUIDO
            for p in self.processos.values()
        )

    def pode_progredir(self):
        return any(
            p.estado in (PRONTO, EXECUTANDO)
            or (
                p.estado == BLOQUEADO
                and p.motivo_bloqueio == "IO"
            )
            for p in self.processos.values()
        )

    def executar(self, passos=None, processo=None):
        if passos is not None and passos <= 0:
            raise ErroProcesso(
                "Quantidade de passos invalida."
            )

        if processo is not None:
            self.obter_processo(processo)

        realizados = 0

        while self.existem_pendentes():
            if (
                passos is not None
                and realizados >= passos
            ):
                break

            if not self.pode_progredir():
                print(
                    "Simulacao pausada: processos "
                    "aguardando recursos."
                )
                break

            if processo is not None:
                alvo = self.obter_processo(processo)

                if alvo.estado == CONCLUIDO:
                    break

            self.passo()
            realizados += 1

        print("\n[RESUMO DA RAM]")
        print(self.resumo_ram())

        print("\n[ESTADO DOS PROCESSOS]")
        print(self.status())

    def resumo_ram(self, limite=12):
        ocupadas = [
            (i, valor)
            for i, valor in enumerate(
                self.memoria.molduras
            )
            if valor is not None
        ]

        linhas = [
            f"Algoritmo: {self.memoria.algoritmo}",
            f"Molduras ocupadas: "
            f"{len(ocupadas)}/"
            f"{self.memoria.total_molduras}",
            f"Paginas no swap: "
            f"{len(self.memoria.swap)}",
            f"Hits: {self.memoria.acertos}",
            f"Page faults: "
            f"{self.memoria.page_faults}",
            f"Substituicoes: "
            f"{self.memoria.substituicoes}",
            "",
            "Moldura | PID | Pagina | Ultimo acesso"
        ]

        for indice, (pid, pagina) in ocupadas[:limite]:
            entrada = self.memoria._entrada_moldura(
                indice
            )

            linhas.append(
                f"{indice:7} | "
                f"{pid:3} | "
                f"{pagina:6} | "
                f"{entrada.ultimo_acesso}"
            )

        if len(ocupadas) > limite:
            linhas.append(
                f"... mais "
                f"{len(ocupadas) - limite} molduras"
            )

        return "\n".join(linhas)

    def status(self):
        linhas = [
            f"Relogio: {self.tempo}ms",
            f"Quantum: {self.quantum}ms",
            "",
            "PID | Nome | Prioridade | Estado | Restante"
        ]

        for processo in self.processos.values():
            linhas.append(
                f"{processo.pid} | "
                f"{processo.nome} | "
                f"{processo.prioridade} | "
                f"{processo.estado} | "
                f"{processo.restante}ms"
            )

        linhas.append("\nFILAS DE PRONTO")

        for prioridade in sorted(self.filas):
            fila = self.filas[prioridade]

            linhas.append(
                f"Prioridade {prioridade}: "
                f"{list(fila)}"
            )

        return "\n".join(linhas)

    def criar_thread(self, processo, nome):
        pai = self.obter_processo(processo)

        if pai.estado == CONCLUIDO:
            raise ErroProcesso(
                "Processo ja concluido."
            )

        chave = (processo, nome)

        if chave in self.threads:
            raise ErroProcesso(
                "Thread ja existente."
            )

        self.threads[chave] = ThreadSimulada(
            nome, processo
        )

        print(
            f"Thread {nome} criada em {processo}."
        )

    def criar_mutex(self, nome):
        if nome in self.mutexes:
            raise ErroProcesso(
                "Mutex ja existente."
            )

        self.mutexes[nome] = Mutex(nome)

        print(f"Mutex '{nome}' criado.")

    def obter_thread_mutex(
        self, processo, thread, mutex
    ):
        chave = (processo, thread)

        if chave not in self.threads:
            raise ErroProcesso(
                "Thread nao encontrada."
            )

        if mutex not in self.mutexes:
            raise ErroProcesso(
                "Mutex nao encontrado."
            )

        return (
            chave,
            self.threads[chave],
            self.mutexes[mutex]
        )

    def adquirir_mutex(
        self, processo, thread, mutex
    ):
        chave, t, m = self.obter_thread_mutex(
            processo, thread, mutex
        )

        if t.estado == CONCLUIDO:
            raise ErroProcesso(
                "Thread concluida."
            )

        if t.estado == BLOQUEADO:
            raise ErroProcesso(
                "Thread ja esta bloqueada."
            )

        if m.proprietario == chave:
            raise ErroProcesso(
                "Thread ja possui este mutex."
            )

        t.estado = EXECUTANDO

        if m.proprietario is None:
            m.proprietario = chave

            print(
                f"[t={self.tempo}ms] "
                f"{thread} adquiriu '{mutex}'."
            )

            t.estado = PRONTO

        else:
            t.estado = BLOQUEADO
            t.mutex_aguardado = mutex

            m.fila.append(chave)

            print(
                f"Mutex ocupado por "
                f"{m.proprietario}."
            )

            print(
                f"Thread {thread}: "
                "EXECUTANDO -> BLOQUEADO"
            )

    def liberar_mutex(
        self, processo, thread, mutex
    ):
        chave, t, m = self.obter_thread_mutex(
            processo, thread, mutex
        )

        if m.proprietario != chave:
            raise ErroProcesso(
                "Somente o proprietario pode "
                "liberar o mutex."
            )

        m.proprietario = None

        print(
            f"{thread} liberou '{mutex}'."
        )

        self.transferir_mutex(m)

    def transferir_mutex(self, mutex):
        while mutex.fila:
            chave = mutex.fila.popleft()
            thread = self.threads.get(chave)

            if (
                thread is not None
                and thread.estado == BLOQUEADO
            ):
                mutex.proprietario = chave
                thread.estado = PRONTO
                pai = self.processos[thread.processo]
                if pai.estado == BLOQUEADO and pai.motivo_bloqueio == "MUTEX":
                    pai.motivo_bloqueio = ""
                    self.enfileirar(pai)
                thread.mutex_aguardado = ""

                print(
                    f"Thread {thread.nome}: "
                    "BLOQUEADO -> PRONTO"
                )

                print(
                    f"Mutex '{mutex.nome}' "
                    f"transferido para {thread.nome}."
                )

                break

    def liberar_recursos_threads(self, processo):
        for chave, thread in self.threads.items():
            if chave[0] == processo:
                thread.estado = CONCLUIDO
                thread.mutex_aguardado = ""

        for mutex in self.mutexes.values():
            mutex.fila = deque(
                chave
                for chave in mutex.fila
                if chave[0] != processo
            )

            if (
                mutex.proprietario is not None
                and mutex.proprietario[0] == processo
            ):
                mutex.proprietario = None
                self.transferir_mutex(mutex)

    def status_mutex(self):
        linhas = ["MUTEXES"]

        for mutex in self.mutexes.values():
            dono = mutex.proprietario or "LIVRE"

            linhas.append(
                f"{mutex.nome}: "
                f"Proprietario={dono} | "
                f"Fila={list(mutex.fila)}"
            )

        linhas.append("\nTHREADS")

        for thread in self.threads.values():
            linhas.append(
                f"{thread.processo}/"
                f"{thread.nome}: "
                f"{thread.estado}"
            )

        return "\n".join(linhas)

    def linha_tempo(self):
        linhas = ["LINHA DO TEMPO DA CPU"]

        if not self.historico:
            return "Nenhuma execucao registrada."

        inicio, fim, nome = self.historico[0]

        for a, b, atual in self.historico[1:]:
            if atual == nome and a == fim:
                fim = b
            else:
                linhas.append(
                    f"[{inicio}-{fim}ms] {nome}"
                )

                inicio, fim, nome = a, b, atual

        linhas.append(
            f"[{inicio}-{fim}ms] {nome}"
        )

        return "\n".join(linhas)

    def metricas(self):
        concluidos = [
            p for p in self.processos.values()
            if p.estado == CONCLUIDO
        ]

        linhas = [
            "METRICAS DO ESCALONADOR",
            "",
            "PID | Processo | Prioridade | "
            "Chegada | Burst | WT | TAT | RT | I/O"
        ]

        soma_wt = 0
        soma_tat = 0
        soma_rt = 0

        for p in concluidos:
            tat = p.conclusao - p.chegada
            rt = p.primeiro_acesso - p.chegada

            soma_wt += p.espera
            soma_tat += tat
            soma_rt += rt

            linhas.append(
                f"{p.pid} | {p.nome} | "
                f"{p.prioridade} | "
                f"{p.chegada}ms | "
                f"{p.burst}ms | "
                f"{p.espera}ms | "
                f"{tat}ms | "
                f"{rt}ms | "
                f"{p.bloqueado}ms"
            )

        quantidade = len(concluidos)

        if quantidade:
            linhas.extend([
                "",
                f"Tempo medio de espera: "
                f"{soma_wt / quantidade:.2f}ms",
                f"Turnaround medio: "
                f"{soma_tat / quantidade:.2f}ms",
                f"Tempo medio de resposta: "
                f"{soma_rt / quantidade:.2f}ms"
            ])

        utilizacao = (
            100 * self.tempo_ocupado / self.tempo
            if self.tempo else 0
        )

        vazao = (
            quantidade / self.tempo
            if self.tempo else 0
        )

        linhas.extend([
            "",
            f"Processos concluidos: {quantidade}",
            f"Tempo total: {self.tempo}ms",
            f"CPU ocupada: {self.tempo_ocupado}ms",
            f"CPU ociosa: {self.tempo_ocioso}ms",
            f"Trocas de contexto: "
            f"{self.trocas_contexto}",
            f"Utilizacao da CPU: "
            f"{utilizacao:.2f}%",
            f"Throughput: "
            f"{vazao:.3f} processos/ms",
            "",
            f"Referencias a paginas: "
            f"{sum(p.referencias for p in self.processos.values())}",
            f"Hits dos processos: "
            f"{sum(p.hits for p in self.processos.values())}",
            f"Page faults dos processos: "
            f"{sum(p.page_faults for p in self.processos.values())}",
            f"Substituicoes na memoria: "
            f"{self.memoria.substituicoes}"
        ])

        return "\n".join(linhas)


AJUDA_CPU = """
ENTREGA 5 - GERENCIAMENTO DE PROCESSOS

CRIACAO DE PROCESSOS

create_process --name NOME --burst 8ms --priority 1
create_process --name NOME --burst 5ms --priority 2 --type normal
create_process --name NOME --burst 4ms --type critical --size 512KB

Syscalls:

--syscall "read_disk at 3ms (duration: 4ms)"
--syscall "random"

EXECUCAO E ESCALONAMENTO

run_simulation --steps 3
run_simulation --process NOME --steps 3
schedule --algorithm Priority_RR --quantum 2ms

O parametro --process indica o processo acompanhado,
mas nao ignora as prioridades dos demais processos.

RELATORIOS

process_status
ram_summary
scheduler_metrics
cpu_timeline

THREADS E MUTEXES

create_thread --process NOME --name T1
create_mutex --name Buffer
mutex_lock --process NOME --thread T1 --mutex Buffer
mutex_unlock --process NOME --thread T1 --mutex Buffer
mutex_status

mutex_event --process NOME --thread T1 --mutex Buffer --at 0ms --action lock
fragmentation_interval --every 5ms
ram_config --frames 3
reset_cpu
cpu_help

Os comandos das entregas anteriores continuam disponiveis.
"""


def opcao(args, nome, padrao=None, obrigatoria=False):
    if nome not in args:
        if obrigatoria:
            raise ErroProcesso(
                f"Falta o argumento {nome}."
            )

        return padrao

    indice = args.index(nome)

    if (
        indice + 1 >= len(args)
        or args[indice + 1].startswith("--")
    ):
        raise ErroProcesso(
            f"Falta o valor de {nome}."
        )

    return args[indice + 1]


def executar_quinta(sistema, memoria, cpu, linha):
    try:
        args = shlex.split(linha)

        if not args:
            return True

        comando = args[0].lower()

        if comando in ("mutex_event", "fragmentation_interval", "reset_cpu", "ram_config"):
            sistema.exigir_root()
            if comando == "mutex_event":
                cpu.agendar_mutex(opcao(args, "--process", obrigatoria=True), opcao(args, "--thread", obrigatoria=True), opcao(args, "--mutex", obrigatoria=True), tempo_ms(opcao(args, "--at", obrigatoria=True)), opcao(args, "--action", obrigatoria=True))
                print("Evento agendado.")
            elif comando == "fragmentation_interval":
                cpu.intervalo_relatorio = tempo_ms(opcao(args, "--every", obrigatoria=True))
            else:
                if cpu.existem_pendentes() or memoria.processos:
                    raise ErroProcesso("Conclua ou libere todos os processos antes de reiniciar.")
                n = int(opcao(args, "--frames", str(memoria.total_molduras)))
                if not 1 <= n <= 65536:
                    raise ErroProcesso("Quantidade de molduras invalida.")
                nova = GerenciadorMemoria(ram_total=memoria.reservado+n*PAGINA, reservado=memoria.reservado, nucleo=memoria.nucleo, algoritmo=memoria.algoritmo)
                memoria.__dict__.update(nova.__dict__)
                cpu.__init__(memoria, quantum=cpu.quantum, sistema=sistema)
                print("Simulacao de CPU e RAM reiniciada; arquivos preservados.")
            return True

        if comando == "cpu_help":
            print(AJUDA_CPU)
            return True

        if comando == "help":
            print(AJUDA_CPU)

            return executar_quarta(
                sistema, memoria, linha
            )

        comandos_cpu = {
            "run_simulation",
            "schedule",
            "process_status",
            "ram_summary",
            "scheduler_metrics",
            "cpu_timeline",
            "create_thread",
            "create_mutex",
            "mutex_lock",
            "mutex_unlock",
            "mutex_status"
        }

        criacao_cpu = (
            comando == "create_process"
            and "--burst" in args
        )

        if comando == "terminate_process":
            nome = opcao(
                args, "--name", obrigatoria=True
            )

            if nome in cpu.processos:
                raise ErroProcesso(
                    "Processo gerenciado pela CPU. "
                    "Execute a simulacao para conclui-lo."
                )

        if (
            comando not in comandos_cpu
            and not criacao_cpu
        ):
            return executar_quarta(
                sistema, memoria, linha
            )

        sistema.exigir_root()

        if criacao_cpu:
            nome = opcao(
                args, "--name", obrigatoria=True
            )

            burst = tempo_ms(
                opcao(
                    args, "--burst",
                    obrigatoria=True
                )
            )

            prioridade = int(
                opcao(args, "--priority", "1")
            )

            tipo = opcao(
                args, "--type", "normal"
            )

            tamanho = tamanho_bytes(
                opcao(args, "--size", "32KB")
            )

            syscall = opcao(
                args, "--syscall"
            )

            cpu.criar_processo(
                nome,
                burst,
                prioridade,
                tipo,
                tamanho,
                syscall
            )

        elif comando == "run_simulation":
            passos = int(
                opcao(args, "--steps", "1")
            )

            processo = opcao(
                args, "--process"
            )

            cpu.executar(passos, processo)

        elif comando == "schedule":
            algoritmo = opcao(
                args,
                "--algorithm",
                "Priority_RR"
            )

            if algoritmo.lower() != "priority_rr":
                raise ErroProcesso(
                    "Use o algoritmo Priority_RR."
                )

            quantum = tempo_ms(
                opcao(args, "--quantum", "2ms")
            )

            if quantum <= 0:
                raise ErroProcesso(
                    "Quantum deve ser positivo."
                )

            cpu.quantum = quantum

            print(
                f"Escalonador Priority_RR | "
                f"Quantum: {quantum}ms"
            )

            print(cpu.status())

            cpu.executar()

            print("\n" + cpu.linha_tempo())
            print("\n" + cpu.metricas())

        elif comando == "process_status":
            print(cpu.status())

        elif comando == "ram_summary":
            print(cpu.resumo_ram())

        elif comando == "scheduler_metrics":
            print(cpu.metricas())

        elif comando == "cpu_timeline":
            print(cpu.linha_tempo())

        elif comando == "create_thread":
            processo = opcao(
                args, "--process", obrigatoria=True
            )

            nome = opcao(
                args, "--name", obrigatoria=True
            )

            cpu.criar_thread(processo, nome)

        elif comando == "create_mutex":
            nome = opcao(
                args, "--name", obrigatoria=True
            )

            cpu.criar_mutex(nome)

        elif comando in ("mutex_lock", "mutex_unlock"):
            processo = opcao(
                args, "--process", obrigatoria=True
            )

            thread = opcao(
                args, "--thread", obrigatoria=True
            )

            mutex = opcao(
                args, "--mutex", obrigatoria=True
            )

            if comando == "mutex_lock":
                cpu.adquirir_mutex(
                    processo, thread, mutex
                )
            else:
                cpu.liberar_mutex(
                    processo, thread, mutex
                )

        elif comando == "mutex_status":
            print(cpu.status_mutex())

    except (ErroProcesso, ErroMemoria, ValueError) as erro:
        print(f"Erro: {erro}")

    except Exception as erro:
        print(f"Erro durante a operacao: {erro}")

    return True


def iniciar():
    sistema = SistemaSeguro()

    memoria = GerenciadorMemoria(
        ram_total=8 * MB,
        reservado=4 * MB,
        nucleo=1 * MB,
        algoritmo="LRU"
    )

    cpu = EscalonadorCPU(
        memoria,
        quantum=2, sistema=sistema
    )

    print("=" * 55)
    print("SIMULADOR DE SISTEMA DE ARQUIVOS - ENTREGA 5")
    print("=" * 55)

    print("Gerenciamento de arquivos, RAID e seguranca")
    print("Memoria hibrida e gerenciamento de processos")
    print("Escalonador: Prioridades + Round-Robin")
    print("Quantum inicial: 2ms")
    print("Digite help para consultar os comandos.")
    print("Digite cpu_help para os comandos da entrega 5.")
    print("Login inicial: login root root123")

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

        if not executar_quinta(
            sistema, memoria, cpu, linha
        ):
            print("Simulador encerrado.")
            break


if __name__ == "__main__":
    iniciar()
