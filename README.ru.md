# ssd-check

Быстрая проверка здоровья SSD на macOS — прежде всего для оценки б/у накопителей перед покупкой/использованием. SMART в человекочитаемом виде с цветовой подсветкой, опциональный self-test, multi-stream benchmark и параллельный surface read с прогрессбаром.

Все операции **read-only**. Запись, форматирование и secure erase не выполняются.

## Установка

```sh
cd ~/workplace/ssd-check
./setup.sh
```

Скрипт:
- ставит `smartmontools` через Homebrew (если нет);
- создаёт `.venv` и ставит `rich` + `questionary`.

Требования: macOS, Python 3.9+, Homebrew.

## Запуск

Интерактивно — меню внешних подключённых дисков:
```sh
sudo ./.venv/bin/python ssd-check.py
```

Конкретное устройство (без меню):
```sh
sudo ./.venv/bin/python ssd-check.py /dev/disk7
```

Включить внутренний системный диск в меню (по умолчанию скрыт):
```sh
sudo ./.venv/bin/python ssd-check.py --allow-internal
```

При выборе внутреннего диска перед каждой I/O-heavy операцией (self-test / benchmark / full read) спросит дополнительное подтверждение.

`sudo` нужен для доступа к raw-устройству `/dev/rdiskN` и вызова `smartctl`.

## Что выводит

### 1. Identity
Модель, серийник, прошивка, capacity, интерфейс, версия NVMe/ATA. Пустые поля скрываются.

### 2. Health Highlights
Ключевые метрики с цветом:
- 🟢 норма
- 🟡 внимание
- 🔴 критично

**NVMe**:

| Метрика | 🟡 Yellow | 🔴 Red |
|---|---|---|
| Overall SMART | — | not passed |
| Critical Warning | — | ≠ 0 |
| Temperature | >70 °C | > warn threshold |
| Percentage Used | >50 % | >80 % |
| Available Spare | <20 % | ≤ threshold |
| Media & Data Integrity Errors | ≥1 | ≥11 |
| Unsafe Shutdowns | >50 % от power cycles | — |
| Power On Hours | >20 000 | >40 000 |
| Error Log Entries | ≥1 | ≥101 |

**SATA/ATA**:

| Метрика | 🟡 | 🔴 |
|---|---|---|
| Reallocated Sectors (5) | ≥1 | ≥11 |
| Current Pending (197) | ≥1 | ≥1 |
| Offline Uncorrectable (198) | ≥1 | ≥1 |
| Reallocation Events (196) | ≥1 | ≥11 |
| Percentage Used (норма attr 231/177) | >50 % | >80 % |
| POH | >20 000 | >40 000 |

### 3. Raw
Полный NVMe health log или таблица ATA SMART attributes — для ручного разбора.

### 4. Verdict
Итоговая сводка на основе триггеров:
- ✅ диск здоров — все метрики в норме;
- ⚠️ внимание — есть жёлтые маркеры (износ, unsafe shutdowns и т.п.);
- ❌ не покупать — есть красные маркеры (failed SMART, pending/uncorrectable sectors, critical warning).

## Дополнительные действия (меню после SMART)

### Short self-test (~2 мин)
`smartctl -t short` — встроенная диагностика контроллера. Определение результата:
1. Парсит `nvme_self_test_log.table[]` / `ata_smart_self_test_log.standard.table[]`.
2. Fallback на текстовый вывод `smartctl -l selftest`.
3. Если диск не хранит историю self-test (как Crucial P310): сравнивает SMART snapshot до/после — если нет новых `media_errors`, `num_err_log_entries`, `critical_warning == 0` и SMART всё ещё PASSED → `✅ PASSED (inferred)`.

### Benchmark seq read (8 GB)
4 параллельных потока `dd` на непересекающихся регионах `/dev/rdiskN`. Суммируется aggregate throughput. Одиночный `dd` на macOS не насыщает NVMe-канал; multi-stream даёт близкое к реальному bandwidth.

Для эталонного числа всё же лучше Blackmagic Disk Speed Test или `fio`.

### Full surface read
Читает весь диск через 4 параллельных Python-потока на непересекающихся регионах.
- Прогрессбар с aggregate скоростью, elapsed и ETA.
- При ошибке чтения чанка — offset и сообщение заносятся в лог, чтение продолжается со следующего чанка (а не падает).
- `Ctrl-C` корректно останавливает воркеры и показывает, сколько успели прочитать.

Типовое время на TB3-мосте (~1.5 GB/s aggregate):
- 512 GB ≈ 5-6 мин
- 1 TB ≈ 11 мин
- 4 TB ≈ 40 мин

## Примерный workflow для б/у SSD

1. Подключить диск → `sudo ./.venv/bin/python ssd-check.py`.
2. Посмотреть Verdict:
   - ❌ → вернуть продавцу.
   - ⚠️ → разобраться с триггерами (unsafe shutdowns часто норма для USB/TB; reallocated/pending — повод отказаться).
   - ✅ → идём дальше.
3. Запустить short self-test → `✅ PASSED`.
4. Бенчмарк → убедиться, что скорости соответствуют заявленным.
5. Full surface read → все сектора читаются без ошибок.
6. Перед отключением: `diskutil eject /dev/diskN`.

## Структура проекта

```
ssd-check/
├── setup.sh            — установка зависимостей
├── requirements.txt    — rich, questionary
├── ssd-check.py        — основной скрипт
├── README.md           — этот файл
└── .venv/              — Python venv (создаёт setup.sh)
```

## Безопасность

- Ни одной операции записи: только `smartctl -a / -t short / -l selftest`, `diskutil list / info` (read-only подкоманды), чтение `/dev/rdiskN` в `/dev/null` (benchmark) или в Python (full read).
- `subprocess` без `shell=True` для всех команд с интерполяцией.
- Внутренний системный диск скрыт по умолчанию, требует `--allow-internal` + подтверждение перед каждым I/O.
- `smartctl -t short` по спецификации NVMe/ATA non-destructive — не трогает user data.
