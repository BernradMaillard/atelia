# Transcription automatique des manuels PDF → Markdown

Ce dossier transforme un manuel PDF du REB en fichiers Markdown propres, avec les
figures en images placées au bon endroit dans le texte.

## Ce que fait le programme

Pour chaque page du PDF :

1. **Figures.** Les photos et les schémas dessinés sont découpés et enregistrés
   dans `images/`. Ils sont insérés dans le texte là où ils se trouvent sur la page,
   juste avant leur légende (« Fig. 1.2 : … »).
2. **Formules.** Les formules MathType sont regroupées et converties en LaTeX :
   `$...$` dans une phrase, `$$...$$` sur sa propre ligne, avec leur numéro (1.27).
   - Les formules sur une ligne (λ = v/f, v<sub>s</sub>, 3,6 × 10⁻³ kg) sont reconstruites
     à partir des caractères du PDF : pas d'erreur de lecture.
   - Les formules sur plusieurs lignes (fractions, racines) sont lues sur l'image
     par le modèle **pix2tex**. Le résultat est contrôlé : les chiffres doivent être
     les mêmes que dans le PDF, sans symbole étrange. Sinon la formule est gardée en
     **image exacte**, avec un texte approché dans la description de l'image.
3. **Texte mal encodé.** Certaines lignes du PDF ont un encodage cassé
   (« ͶǤʹǤͳ » au lieu de « 4.2.1 »). Elles sont relues par OCR (Tesseract).
4. **Mise en forme.** En-têtes et pieds de page retirés, paragraphes recollés,
   titres (`## 1.4`, `### 1.4.1`), listes à puces, questions numérotées,
   exposants et indices (10⁻⁴, m², vₛ), tableaux en tableaux Markdown.
5. **Doubles pages.** Le guide de l'enseignant met deux pages imprimées sur une
   page PDF : elles sont lues l'une après l'autre (gauche, puis droite).

## Ce qu'on obtient

Pour chaque manuel, un dossier contenant :

| Fichier | Contenu |
| --- | --- |
| `00-Introduction.md` | les pages avant l'unité 1 |
| `Unit-01_Sound-Waves.md`, … | un fichier par unité, titre `# Unit 1: Sound Waves` |
| `REB_Physics_S6_Student_Book.md` | le manuel complet en un seul fichier |
| `images/` | figures (`..._p045_fig1.png`) et formules gardées en image (`..._eq2.png`) |
| `rapport.json` | nombre de pages, figures, formules, lignes relues par OCR |

Chaque page commence par `<!-- pdf-page: N -->` : c'est le repère que lit
`rag/ingest.py` pour citer la page du manuel.

## Installation (une seule fois)

```bash
pip install -r requirements.txt
```

Il faut aussi **Tesseract** pour le texte mal encodé :
- Windows : installeur sur https://github.com/UB-Mannheim/tesseract/wiki
- Linux : `sudo apt install tesseract-ocr`

Au premier lancement, pix2tex télécharge son modèle (environ 120 Mo).

## Utilisation

```bash
# les trois manuels de physique
python transcrire.py ../data/cours/REB_Physics_S6_Student_Book.pdf ../data/cours/REB_Physics_S6_Teacher_Guide.pdf ../data/cours/REB_Physics_S6_Experiments_Guide.pdf --out sortie_markdown

# seulement quelques pages, pour vérifier
python transcrire.py ../data/cours/REB_Physics_S6_Student_Book.pdf --pages 40-60 --out essai

# plus rapide, sans le modèle de formules (les formules complexes restent en image)
python transcrire.py MANUEL.pdf --sans-latex
```

Le programme marche pour n'importe quel manuel REB (Économie, Mathématiques…).
Une relance est plus rapide : les formules déjà lues sont gardées dans
`.cache_formules.json`.

## Limites connues

- pix2tex se trompe parfois sur une formule compliquée. Le contrôle des chiffres
  rejette la plupart des erreurs, mais vérifiez les formules importantes.
- Quand le PDF contient lui-même du texte en double (lignes superposées), le
  doublon apparaît aussi dans le Markdown.
- Les encadrés à deux colonnes (titre d'expérience) peuvent mélanger leurs deux
  colonnes ligne par ligne.
