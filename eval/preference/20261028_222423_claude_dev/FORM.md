# Google Form: text and steps

Text in code blocks and in backticks is pasted into Google Forms as it is. The steps are for the student.

## Steps

1. Create a blank form at forms.google.com.
2. Paste the form title and the form description (below).
3. For each example (1 to 6) add a multiple-choice question. Paste its title, attach `varsel_N.png` with the picture button on the question, add the three answers `A`, `B` and `Like gode`, and switch Required on.
4. Add the last question (paragraph type, Required off).
5. In Settings set "Collect email addresses" to "Do not collect". Leave "Limit to 1 response" off (it forces sign-in). Do not shuffle the question order.
6. Set the confirmation message (below) and send the link.
7. Afterwards open Responses, choose "Download responses (.csv)" and save the file as `responses.csv` in this folder (unzip it first if needed).
8. Read the free-text answers and remove any names before committing.
9. Run `python scripts/score_preference.py <this folder>`.

## Form title

```
To versjoner av samme farevarsel: hvilken er best?
```

## Form description

```
Dette er en liten undersøkelse i et studentprosjekt om flom- og jordskredvarsler i Innlandet.

Du får se seks varsler fra NVE fra tidligere år. Varslene er gamle og gjelder ikke nå.

Hvert varsel vises i to versjoner, A og B. Sted, datoer og farenivå er like. Bare den korte teksten er forskjellig: den ene er skrevet av en AI-modell, den andre av en fast mal. Du får ikke vite hvilken som er hvilken.

Velg den versjonen du synes er best. Det tar omtrent tre minutter. Vi lagrer ikke navn eller e-postadresse.
```

## Questions

### Question 1

- Type: multiple choice, required
- Title: `Varsel 1 av 6: Hvilken er best, A eller B?`
- Picture: `varsel_1.png`
- Answers: `A`, `B`, `Like gode`

### Question 2

- Type: multiple choice, required
- Title: `Varsel 2 av 6: Hvilken er best, A eller B?`
- Picture: `varsel_2.png`
- Answers: `A`, `B`, `Like gode`

### Question 3

- Type: multiple choice, required
- Title: `Varsel 3 av 6: Hvilken er best, A eller B?`
- Picture: `varsel_3.png`
- Answers: `A`, `B`, `Like gode`

### Question 4

- Type: multiple choice, required
- Title: `Varsel 4 av 6: Hvilken er best, A eller B?`
- Picture: `varsel_4.png`
- Answers: `A`, `B`, `Like gode`

### Question 5

- Type: multiple choice, required
- Title: `Varsel 5 av 6: Hvilken er best, A eller B?`
- Picture: `varsel_5.png`
- Answers: `A`, `B`, `Like gode`

### Question 6

- Type: multiple choice, required
- Title: `Varsel 6 av 6: Hvilken er best, A eller B?`
- Picture: `varsel_6.png`
- Answers: `A`, `B`, `Like gode`

### Question 7

- Type: paragraph, not required
- Title: `Hva gjorde at du valgte som du gjorde? (valgfritt)`

## Confirmation message

```
Takk for hjelpen!
```
