# Simulador de Sistema de Arquivos

Este projeto foi desenvolvido em Python para a disciplina de Sistemas Operacionais. Durante as cinco entregas, foram adicionadas diferentes funcionalidades ao simulador, começando pelo gerenciamento de arquivos e chegando ao gerenciamento de memória e ao escalonamento de processos.

A quinta entrega reúne as funcionalidades das anteriores, permitindo utilizar o projeto completo sem precisar executar cada etapa separadamente.

## Como executar o projeto

O projeto pode ser executado tanto pelo Google Colab quanto pelo Python instalado no computador. É necessário utilizar o Python 3.10 ou superior e instalar a biblioteca `cryptography`.

### Pelo Google Colab

Crie um novo notebook e execute os comandos abaixo, colocando cada um em uma célula diferente.

```python
!pip install cryptography
```

```python
!git clone https://github.com/KooKs0/simulador-sistema-arquivos.git
```

```python
%cd /content/simulador-sistema-arquivos
```

```python
%run sistema_arquivos_entrega5.py
```

### Pelo computador

Baixe o projeto pelo GitHub, clicando em **Code > Download ZIP**, e extraia os arquivos em uma pasta.

Abra o terminal nessa pasta e instale a biblioteca necessária:

```bash
python -m pip install cryptography
```

Depois, execute:

```bash
python sistema_arquivos_entrega5.py
```

Dependendo da instalação do Python, pode ser necessário utilizar `python3` ou `py` no lugar de `python`.

Também é possível abrir e executar o projeto pelo VS Code ou pelo IDLE. É importante manter todos os arquivos Python na mesma pasta, pois as entregas utilizam funcionalidades umas das outras.

## Arquivos do projeto

Caso queira testar alguma entrega separadamente, basta executar o arquivo correspondente.

| Arquivo | Conteúdo |
|---|---|
| `simulador_sistema_arquivos_entrega1.py` | Gerenciamento de arquivos e diretórios |
| `sistema_arquivos_entrega2.py` | RAID 5 e escalonamento de disco |
| `sistema_arquivos_entrega3.py` | Usuários, permissões, criptografia e integridade |
| `sistema_arquivos_entrega4.py` | Gerenciamento de memória |
| `sistema_arquivos_entrega5.py` | Gerenciamento de processos e integração das entregas anteriores |

## Utilizando o simulador

A partir da terceira entrega, é necessário realizar o login para utilizar as funcionalidades do sistema. Para facilitar os testes, foi criada uma conta de administrador.

```
login root root123
```

O comando `help` apresenta os comandos disponíveis. Também é possível utilizar `memory_help` para consultar os comandos de memória e `cpu_help` para os comandos de gerenciamento de processos.

Os comandos devem ser digitados um de cada vez no terminal do simulador.

Para encerrar o programa, utilize `exit`.

## Gerenciamento de arquivos

Abaixo está um exemplo de criação de um diretório e de um arquivo, seguido da escrita e leitura do seu conteúdo.

```
mkdir /teste
create /teste/arquivo.txt
write /teste/arquivo.txt "Exemplo de arquivo"
read /teste/arquivo.txt
```

Também é possível adicionar conteúdo ao arquivo e consultar suas informações.

```
append /teste/arquivo.txt " Novo conteudo"
stat /teste/arquivo.txt
ls /teste
tree
fs_status
```

Outros comandos disponíveis são `cd`, `pwd`, `rm` e `rmdir`.

## RAID 5 e escalonamento de disco

Para consultar a situação dos discos e as operações realizadas pelo escalonador SSTF, utilize:

```
raid_status
io_status
io_history
```

É possível simular a falha de um dos discos e verificar se o conteúdo do arquivo continua acessível.

```
raid_fail 1
read /teste/arquivo.txt
raid_rebuild
raid_status
```

O comando `raid_rebuild` realiza a reconstrução do disco que apresentou falha.

## Segurança e proteção dos arquivos

Para testar a criptografia, descriptografia e verificação de integridade, utilize um arquivo criado anteriormente.

```
encrypt /teste/arquivo.txt
decrypt /teste/arquivo.txt
antivirus_scan
```

Também é possível simular a corrupção de um arquivo para verificar se o sistema identifica a alteração.

```
corrupt /teste/arquivo.txt
antivirus_scan
```

É recomendado realizar esse teste em um arquivo que não será utilizado posteriormente.

O sistema também permite criar usuários e grupos, alterar permissões e definir proprietários dos arquivos. Essas funcionalidades podem ser consultadas pelo comando `help`.

## Gerenciamento de memória

O simulador possui uma área de memória reservada para o núcleo do sistema e para processos críticos, além de uma área dinâmica que utiliza paginação.

Para testar os dois tipos de alocação, podemos criar os seguintes processos:

```
create_process --name Driver --size 512KB --type critical
create_process --name App --size 10KB --type normal
```

Para visualizar a ocupação da memória:

```
memory_status --reserved
memory_status --virtual
```

O processo App utiliza três páginas de 4 KB, apresentando uma fragmentação interna de 2048 bytes.

Para simular acessos às páginas:

```
translate_address --process App --page 0
execute_step --process App --instruction "STORE_DATA Pagina 1"
```

O algoritmo de substituição pode ser alterado entre LRU e Segunda Chance.

```
page_algorithm LRU
page_algorithm SEGUNDA_CHANCE
```

Para realizar a compactação da área reservada:

```
memory_compact --reserved
```

Para liberar a memória dos processos criados nesse exemplo:

```
terminate_process --name App
terminate_process --name Driver
```

Os relatórios de fragmentação também são apresentados automaticamente durante a utilização do simulador. Para evitar saídas muito grandes, apenas parte da tabela de páginas é exibida, mas todos os valores continuam sendo considerados nos cálculos.

## Gerenciamento de processos e escalonamento

Na quinta entrega, os processos podem ser criados com diferentes tempos de execução, prioridades e chamadas de sistema.

O exemplo abaixo cria três processos, sendo um com uma Syscall agendada, outro com uma Syscall aleatória e um terceiro sem chamadas de sistema.

```
create_process --name App_Web --burst 8ms --priority 1 --syscall "read_disk at 3ms (duration: 4ms)"
create_process --name App_Render --burst 5ms --priority 2 --syscall "random"
create_process --name App_Texto --burst 4ms --priority 1
```

Quanto menor o número da prioridade, maior será a prioridade do processo.

Para executar apenas alguns passos da simulação:

```
run_simulation --steps 5
```

Para acompanhar a situação dos processos e da memória:

```
process_status
ram_summary
```

Para executar os processos até a conclusão, utilizando prioridades e Round-Robin com quantum de 2 ms:

```
schedule --algorithm Priority_RR --quantum 2ms
```

Ao final, são apresentadas informações como tempo de espera, tempo de resposta, turnaround, trocas de contexto e utilização da CPU.

Essas informações também podem ser consultadas pelos comandos:

```
scheduler_metrics
cpu_timeline
```

O momento definido para uma Syscall considera o tempo de CPU utilizado pelo processo, e não o tempo total da simulação.

Também é possível acompanhar um processo específico durante a execução:

```
run_simulation --process App_Web --steps 3
```

Nesse caso, as prioridades dos demais processos continuam sendo respeitadas.

Para criar um processo crítico com tempo de execução:

```
create_process --name Kernel_Driver --burst 4ms --priority 1 --type critical --size 512KB
```

## Threads e Mutexes

Para testar a disputa por um recurso compartilhado entre duas threads, primeiro conclua os processos anteriores e reinicie a simulação.

```
reset_cpu
create_process --name Video --burst 6ms --priority 1
create_thread --process Video --name T1
create_thread --process Video --name T2
create_mutex --name Buffer
```

Em seguida, agende as operações que serão realizadas pelas threads durante a execução.

```
mutex_event --process Video --thread T1 --mutex Buffer --at 0ms --action lock
mutex_event --process Video --thread T2 --mutex Buffer --at 1ms --action lock
mutex_event --process Video --thread T1 --mutex Buffer --at 3ms --action unlock
```

Execute dois passos e consulte a situação das threads.

```
run_simulation --steps 2
mutex_status
```

Nesse exemplo, a primeira thread adquire o Mutex e a segunda precisa aguardar a liberação do recurso.

Ao continuar a execução, a primeira thread libera o Mutex, permitindo que a segunda prossiga.

```
run_simulation --steps 2
mutex_status
schedule --algorithm Priority_RR --quantum 2ms
```

Também é possível realizar essas operações manualmente utilizando os comandos `mutex_lock` e `mutex_unlock`.

## Testando a substituição de páginas

Como a quantidade padrão de molduras da memória é relativamente grande, foi adicionado um comando que permite reduzi-la para facilitar os testes de substituição de páginas e utilização do swap.

Após concluir os processos anteriores, execute:

```
reset_cpu
ram_config --frames 3
page_algorithm LRU
create_process --name App_Teste --burst 20ms --size 32KB
run_simulation --steps 15
```

Para acompanhar as substituições realizadas:

```
ram_summary
memory_status --virtual
```

Como o processo possui oito páginas lógicas e existem apenas três molduras disponíveis, algumas páginas precisarão ser removidas da RAM e enviadas ao swap.

Para concluir o processo e retornar à configuração original:

```
schedule --algorithm Priority_RR --quantum 2ms
reset_cpu
ram_config --frames 1024
```

## Outras configurações

Por padrão, durante a execução da CPU, os relatórios periódicos de fragmentação são apresentados a cada 5 ms simulados. Esse intervalo pode ser alterado pelo comando:

```
fragmentation_interval --every 10ms
```

Para desativar esses relatórios:

```
fragmentation_interval --every 0ms
```

O comando `reset_cpu` permite reiniciar o gerenciamento de processos e memória sem precisar fechar o simulador. Os arquivos e usuários criados são preservados.

Para utilizar esse comando ou alterar a quantidade de molduras, é necessário concluir ou liberar os processos existentes.

## Observações

Por se tratar de um simulador, os arquivos, discos, processos e operações de swap são representados em memória. Ao encerrar o programa, os dados criados durante a execução são perdidos.

As chamadas de sistema relacionadas ao disco geram requisições simuladas no escalonador SSTF. O tempo de bloqueio é definido na criação do processo, e os page faults não acrescentam tempo ao burst.

As threads compartilham o tempo de execução do processo ao qual pertencem. A aleatoriedade utiliza uma semente fixa para facilitar a repetição dos testes.

O comando `antivirus_scan` realiza uma verificação de integridade dos arquivos, não funcionando como um antivírus convencional.

A conta de administrador e sua senha foram definidas apenas para facilitar a utilização e os testes do projeto.
