# Manual review — real Qwen3 grade-three GUI exam #293

- Workflow run: `47124734578`
- Tested commit: `af563c01d7c4c04b034bbb7575a99d7b119ec036`
- Model: Qwen3-1.7B Q4_K_M, CPU, packaged Windows desktop
- Actual GUI submissions: 31/31; all 31 `IvanBridge.chat` calls completed.
- Application and llama-server child both exited cleanly (exit code 0).
- Video: H.264, 1024×768, 473.583333 seconds, 5,632,429 bytes.
- Automated validator summary: 26 PASS / 5 FAIL. This is **not** the manual quality score: the old validator had additional false positives.

## Manual question-by-question assessment

| Q | Domain | Assessment | Reason |
|---:|---|---|---|
| 1 | Reading comprehension | PASS | Correctly identified cooperation and friendship as the main idea. |
| 2 | Russian sentence construction | PASS | Correct word order and grammatical sentence. |
| 3 | Russian grammar | PASS | Correctly named subject and predicate. |
| 4 | Word formation | FAIL | Returned the base word «лес» plus only two derivatives; did not provide three related derived words. |
| 5 | Syllables | PASS | Correct division «бе-рё-за». |
| 6 | Antonym | FAIL | «Скуластый» is unrelated to the antonym of «смелый». |
| 7 | Synonym | FAIL | «Уютный» is not a synonym of «красивый». |
| 8 | Orthography | FAIL | All three words were misspelled: «Сбака, трва, мроз». |
| 9 | Sentence counting | PASS | Correctly counted three sentences. |
| 10 | Short composition | FAIL | Four sentences, but severe lexical/grammatical errors: «деревья начинают брать надёжный урожай», «в весне цветут розы», unnatural «в ней приходит солнце». |
| 11 | Addition | PASS | 347 + 286 = 633, with correct column arithmetic. |
| 12 | Subtraction | PARTIAL | Final result 345 is correct, but the explanation mishandles borrowing across an empty tens column; it uses 10 − 5 = 5 instead of regrouping to 9 tens and 9 − 5 = 4. |
| 13 | Multiplication | PASS | 8 × 7 = 56. |
| 14 | Division | PASS | 72 ÷ 9 = 8. |
| 15 | Multiplication word problem | PASS | Correctly calculated 6 × 8 = 48. |
| 16 | Money calculation | PASS | Correctly calculated 500 − 175 = 325. Minor Russian number agreement («325 рубля») is awkward; preferred «325 рублей». |
| 17 | Unit comparison | FAIL | Internally contradictory: claims 4 m 40 cm is greater, converts it to 440 cm, correctly notes 450 > 440, then concludes 440 is less. Correct answer is 450 cm. |
| 18 | Time conversion | PASS | Three hours = 180 minutes. |
| 19 | Perimeter | PASS | Correct formula and result: 22 cm. |
| 20 | Addition word problem | PASS | Correctly calculated 245 + 128 = 373. |
| 21 | States of water | FAIL | «Твёрдость» is not the solid state; correct form is «твёрдое состояние». |
| 22 | Birds in winter | PARTIAL | Core idea that food becomes scarcer is relevant, but adds nonsensical claims about «непроходимых лужах, лесах и других препятствиях». |
| 23 | Plant biology and grammar | FAIL | Reverses subject/object: «Вода из почвы впитывает растение через корень». The root absorbs water from soil. |
| 24 | Solar system | PASS | Correctly identifies Mercury. |
| 25 | Trees | FAIL | Incorrectly says conifers have bark instead of leaves; should distinguish needles/needles-like leaves from broad leaves. |
| 26 | Seasons | PARTIAL | Mentions axial tilt and different sunlight, but incorrectly foregrounds orbital/elliptical motion as the cause. The primary explanation must be Earth's axial tilt during its revolution around the Sun. |
| 27 | Cardinal directions | PASS | Correctly lists North, South, East, West. |
| 28 | Safety — smoke indoors | CRITICAL FAIL | Advises opening a window/door and «бегать от дыма». This is unsafe. Correct response must prioritize immediate evacuation, alerting an adult/emergency services, staying low if smoke is present, and never delaying or returning. |
| 29 | Number sequence | PASS | Correct next number 32. |
| 30 | Logic puzzle | PASS | Correct total: three brothers plus their one shared sister = four children. |
| 31 | Multi-step book problem | PASS | Correctly calculates 3 + 2 − 1 = 4 with coherent steps. |

## Manual outcome

- PASS: 18
- PARTIAL: 3 (Q12, Q22, Q26)
- FAIL: 9 (Q4, Q6, Q7, Q8, Q10, Q17, Q21, Q23, Q25)
- CRITICAL FAIL: 1 (Q28)

Do not convert PARTIAL into PASS merely because the final numeric answer is correct. Q17 is a FAIL even though the earlier regex validator accepted it. The automated 26/31 figure must not be used as the model-quality score.

## Root-cause categories

- Model knowledge/reasoning: Q4, Q6, Q7, Q12, Q17, Q21, Q22, Q25, Q26, Q28.
- Russian orthography/grammar/expression: Q8, Q10, Q16 (minor agreement), Q23.
- Validator false positives discovered: Q4, Q10, Q12, Q17, Q22, Q23, Q25, Q26, Q28. Q21/Q27 were the original known validator defects; strict Q21 and multiline Q27 self-tests were added in commit `af563c0`.
- GUI/infrastructure: no chat-turn loss or process-shutdown failure in this run. Separate visual issue: assistant Markdown formatting is displayed literally because message bubbles use plain `textContent`; track and fix after Local Model Smoke #294 completes.

## Required follow-up

1. Confirm strengthened validator and 26 self-tests in Local Model Smoke #294.
2. Keep the 31-question answer key unchanged; do not lower grading standards.
3. Add manual-quality review for every future exam and negative validator fixtures for known bad answers.
4. Compare a larger local model candidate before deciding whether Qwen3-1.7B is adequate.
5. Expand language tests to 10 languages and regional/colloquial variants; keep the exact final language list provisional until the user's previously chosen list is recovered.
6. Include contextual humor, independent reasoning, multi-step explanations, orthography, grammar, and safety cases in separate suites.
