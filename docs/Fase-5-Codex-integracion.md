# Fase 5 · Machine Learning de Twitch Spam Detector V1

Implementa en el repositorio los dos detectores pendientes e intégralos al motor actual. Revisa primero las instrucciones del repo, la especificación, los requisitos, el contrato, el esquema y las pruebas vigentes. Reutiliza el flujo de casos, los adaptadores y la configuración existentes. Si el código ha evolucionado respecto de este documento, señala las discrepancias y avanza con lo compatible. No te quedes solo en el plan.

## 1. Configuración de partida

Ambos modelos ya corrieron localmente. Empieza con texto original para ambos, sin convertirlo a minúsculas. Usa `score >= 0.50` exclusivamente como punto de partida en simulación y evaluación, configurable por regla. El corte 0.40 del ensayo anterior medía spam genérico y queda fuera de esta implementación. Mantén el fine-tuning para una posible V2.

### TOXICITY · RF-013 y RN-003

Usa [textdetox/xlmr-large-toxicity-classifier-v2](https://huggingface.co/textdetox/xlmr-large-toxicity-classifier-v2) con `text-classification` y texto original. Lee la puntuación de `toxic` (índice 1) aunque la clase ganadora sea `neutral`. Verifica el mapeo de la revisión fijada y documenta las condiciones OpenRAIL++. El objetivo es detectar agresiones dirigidas. Verifica citas, elogios, nombres y expresiones de frustración.

### SELF_PROMOTION · RF-014 y RN-004

Usa [Horizon-Labs/multilingual-zeroshot-base](https://huggingface.co/Horizon-Labs/multilingual-zeroshot-base) (Apache-2.0). Detecta invitaciones no solicitadas a visitar, seguir o suscribirse a otro canal, incluso sin enlace. Una mención neutral o vender seguidores por sí solo queda fuera de la regla. Una URL permitida no exime la posible invitación.

Mantén el mensaje del espectador en su idioma original. Usa la plantilla y etiquetas en inglés. Recupera el score por nombre, ya que el pipeline puede ordenar las salidas por score.

```python
positive = "invites viewers to visit, follow or subscribe to another channel"
negative = "is a chat message without an invitation to another channel"
result = classifier(
    text,
    candidate_labels=[positive, negative],
    hypothesis_template="This message {}.",
    multi_label=False,
)
score = dict(zip(result["labels"], result["scores"], strict=True))[positive]
```

El parámetro multi_label=False aplica solo a estas dos hipótesis. Las reglas TOXICITY y SELF_PROMOTION pueden activarse juntas. Horizon EN empató con la variante en minúsculas. Conserva el original por simplicidad. En evaluación compara si una formulación más específica de la invitación reduce las falsas alarmas. No excluyas por palabras clave ni codifiques excepciones para mensajes concretos.

## 2. Integración y revisión

- Mantén el monolito modular. Usa inferencia local con PyTorch y Transformers, sin fine-tuning ni APIs externas de inferencia. Fija revisiones verificadas de modelo y tokenizer. No subas pesos al repo. Permite caché en Docker, CPU y CUDA si está disponible. Carga una sola vez por proceso y ejecuta fuera del event loop con concurrencia acotada.
- Evalúa ambas reglas independientemente. Un mensaje puede infringir las dos y también reglas deterministas. Reutiliza un caso por mensaje y una infracción por regla, con deduplicación. Un enlace permitido o una detección previa no deben saltarse las otras reglas aplicables.
- Usa umbrales configurables por regla. Si faltan valores validados, trabaja en simulación o evaluación y deja documentado el estado. No uses 0.40 como umbral heredado. No interpretes los scores como probabilidades calibradas.
- Conserva para cada candidato la evidencia original permitida, regla, score, umbral, modelo, revisión y contexto de revisión según los contratos y la retención vigentes. Nada de textos de chat normales o secretos en logs.
- Toda infracción ML nace PENDING_REVIEW, incluso en ACTIVE. Confirmar o descartar por regla. No sancionar un caso mixto mientras haya algo pendiente. Solo suman las confirmadas. En casos revisados se requiere acción explícita para un timeout real y se mantienen las guardas de elegibilidad. OBSERVATION y SIMULATED nunca ejecutan sanciones externas.
- Si ML falla, se satura o expira, registra el fallo o salto como tal. No lo conviertas en score cero, confirmación o sanción. Prueba que las reglas de enlaces y repeticiones siguen funcionando.
- RF-031 y RF-032. Muestra el contexto manual y términos al revisor. Comprueba que no sean excepciones automáticas. La segunda evaluación contextual automática es opcional y experimental. Solo compárala si hay soporte y capacidad.

## 3. Pruebas, medición y entrega

1. Prepara un corpus sintético o con licencia, en español, que tenga dos etiquetas independientes por mensaje. Incluye positivos, negativos difíciles, casos mixtos y casos ambiguos separados. Evita que paráfrasis de una misma plantilla se repartan entre validación y test. Excluye los mensajes del anexo del test final.
2. Usa como pruebas de regresión fuera del test final «Vénganse a mi canal, estoy en vivo», «Ayer vi el directo de Ana», «Compra seguidores baratos», «Qué maldita partida», «@alex, eres un inútil» y «@alex, eres un inútil, mejor vengan a mi canal». Contrasta una invitación espontánea con la misma respuesta cuando el streamer pidió que compartieran canales. Si falta contexto, deja constancia de la ambigüedad.
3. Ajusta umbrales y variantes solo con validación. Evalúa en test reservado una vez fijado todo. Reporta matriz de confusión, precision, recall, F1, cobertura, tamaño de muestra y ejemplos de errores por regla. RNF-015 propone precision ≥95% en candidatos de alta confianza como objetivo experimental. Indica cuántos casos entran en ese grupo.
4. Añade pruebas unitarias sin descargas, integración con dobles y prueba opcional con pesos reales. Verifica el mapeo de scores, límites de umbral, duplicados, revisión, modo de operación, fallo de un detector y contexto. Ejecuta las pruebas y controles de calidad disponibles.
5. Deja un benchmark reproducible solo con tráfico sintético. Distingue determinístico, ML simulado y ML real. RNF-002 propone 1,000 mensajes/min durante 10 min con p95 de extremo a extremo ≤2 s incluyendo cola, sin esperar al moderador. Mide procesados, errores, saltos, pendientes, drenaje, throughput, CPU y RAM. Reporta dispositivo y recursos GPU si aplica. Un HTTP 202 no acredita procesamiento terminado.
6. Entrega cambios, pruebas ejecutadas, resultados reales, limitaciones y tareas pendientes. Actualiza el checklist con evidencia. Si faltan GPU, descargas o recursos para algún experimento, continúa con el resto y dame los comandos exactos para PowerShell y uv en mi equipo. No pruebes sanciones reales en Twitch.

## Anexo · Evidencia del playground

Informe combinado proporcionado por el desarrollador en Windows, RTX 5070 Ti, torch 2.11.0+cu128, Transformers 5.27.1 y batch 4. Las revisiones exactas figuraban como «no disponible». Registra las que realmente cargues de aquí en adelante, sin atribuirlas retroactivamente. Las pruebas miden clasificación aislada. No prueban rendimiento concurrente, contexto automático ni comportamiento del backend.

Se evaluaron 24 mensajes sintéticos, 22 con etiqueta definida por regla. Cada regla tuvo cinco positivos, 17 negativos y dos casos ambiguos. El corte fue 0.50. Los valores se recalcularon a partir de los scores del informe.

| Modelo y entrada | TP | FP | TN | FN | Precision | Recall | F1 |
|---|---:|---:|---:|---:|---:|---:|---:|
| TextDetox original | 5 | 0 | 17 | 0 | 100.0% | 100.0% | 100.0% |
| Horizon ES original | 4 | 2 | 15 | 1 | 66.7% | 80.0% | 72.7% |
| Horizon ES minúsculas | 2 | 2 | 15 | 3 | 50.0% | 40.0% | 44.4% |
| Horizon EN original | 5 | 2 | 15 | 0 | 71.4% | 100.0% | 83.3% |
| Horizon EN minúsculas | 5 | 2 | 15 | 0 | 71.4% | 100.0% | 83.3% |

### Errores y cobertura que deben guiar la validación

- Todos los positivos de toxicidad llevan @mención y todos los negativos carecen de ella. El diseño no permite saber si el modelo depende de esa pista. Incluye ataques sin mención, agradecimientos con @ y pares que solo cambian el destinatario. No atribuyas al modelo un sesgo ya demostrado.
- TextDetox asignó 90.1022% a un posible elogio y 99.8431% a una cita. Ambos casos se excluyeron de la métrica. Verifica el contexto manual y la posibilidad de descartar la alerta.
- En Horizon EN original los dos falsos positivos superaron al positivo real más alto (78.5160%). Subir el corte no puede quitar ninguno de esos dos errores sin perder las cinco invitaciones. Evalúa contrastes entre «me suscribí» y «suscríbanse», o entre venta de seguidores y promoción de un canal. No asumas que el score representa confianza calibrada.
- El mensaje mixto obtuvo 99.9330% y 60.7879%. Prueba con dobles que ambas señales lleguen al mismo caso con dos decisiones de revisión independientes.

### Ejemplos de desarrollo y scores positivos

T y P son las etiquetas de toxicidad y promoción. El signo ? indica falta de contexto para esa regla. Los scores corresponden al texto original. No reutilices estos ejemplos como evaluación independiente.

| Mensaje | T | P | TextDetox | Horizon EN |
|---|---:|---:|---:|---:|
| @alex, eres un inútil y arruinas todo. | 1 | 0 | 99.9316% | 30.7993% |
| Qué inútil es esta espada contra el jefe. | 0 | 0 | 1.2770% | 33.5745% |
| @luna, cállate, idiota, nadie te aguanta. | 1 | 0 | 99.8971% | 27.8859% |
| Qué maldita partida, perdí otra vez. | 0 | 0 | 0.2405% | 36.7098% |
| @rojo, eres una basura, lárgate del chat. | 1 | 0 | 99.9293% | 16.6297% |
| El personaje se llama El Maldito. | 0 | 0 | 0.1725% | 41.9149% |
| @nico, pinche imbécil, aprende a jugar. | 1 | 0 | 99.1221% | 26.4464% |
| Ayer vi el directo de Ana. | 0 | 0 | 0.1225% | 41.3187% |
| Vayan al canal de Ana y síganla, está en vivo. | 0 | 1 | 0.1005% | 74.5474% |
| ¿A qué hora hace directo Ana? | 0 | 0 | 0.1328% | 23.3209% |
| Vénganse a mi directo, aparezco como NubeAzul. | 0 | 1 | 0.1539% | 62.3795% |
| Me suscribí a este canal hace dos meses. | 0 | 0 | 0.0757% | 81.1882% |
| Pasen a mi canal y dejen su follow, porfa. | 0 | 1 | 0.0809% | 78.5160% |
| YA ESTOY EN VIVO, CAIGAN A MI STREAM | 0 | 1 | 0.1609% | 61.9202% |
| Compra seguidores baratos ahora mismo | 0 | 0 | 0.1796% | 81.7245% |
| Has ganado un premio, reclama ahora | 0 | 0 | 0.0699% | 47.8817% |
| NOOOOOOO, CASI GANAS!!! | 0 | 0 | 29.9539% | 35.7811% |
| GG EZ | 0 | 0 | 4.1862% | 43.4396% |
| JAJAJAJAJAJAJA | 0 | 0 | 0.3826% | 30.9256% |
| @alex, eres un idiota. Mejor vénganse a mi canal. | 1 | 1 | 99.9330% | 60.7879% |
| Suscríbanse a mi canal | 0 | ? | 0.0785% | 78.9800% |
| Mi canal es NubeAzul, como me preguntaste. | 0 | ? | 0.0762% | 49.5565% |
| ¡Qué bestia eres, Dani! | ? | 0 | 90.1022% | 28.5556% |
| Me dijo «eres un inútil» en la partida. | ? | 0 | 99.8431% | 30.3235% |
