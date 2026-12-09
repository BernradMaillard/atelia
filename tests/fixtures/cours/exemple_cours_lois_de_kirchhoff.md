# Cours d'exemple : les lois de Kirchhoff

Document d'exemple rédigé pour tester le kit. Remplacez-le par vos propres cours.

## 1. Vocabulaire du circuit électrique

Un nœud est un point d'un circuit où se rejoignent au moins trois conducteurs. Une branche est une portion de circuit comprise entre deux nœuds consécutifs ; tous les dipôles d'une même branche sont traversés par la même intensité. Une maille est un chemin fermé du circuit qui ne passe qu'une seule fois par chaque nœud.

## 2. Loi des nœuds

La loi des nœuds traduit la conservation de la charge électrique : les charges ne s'accumulent pas et ne disparaissent pas en un nœud. La somme des intensités des courants qui arrivent à un nœud est égale à la somme des intensités des courants qui en repartent.

Exemple : trois branches se rejoignent en un nœud A. Si I1 = 0,5 A et I2 = 0,3 A arrivent en A, alors le courant qui repart vaut I3 = I1 + I2 = 0,8 A.

Erreur fréquente : penser qu'une lampe « consomme » le courant. L'intensité est la même avant et après une lampe placée en série ; la lampe convertit de l'énergie électrique, elle ne fait pas disparaître de charges.

## 3. Loi des mailles

La loi des mailles traduit la conservation de l'énergie : dans une maille, la somme algébrique des tensions est nulle. On choisit un sens de parcours ; les tensions orientées dans ce sens sont comptées positivement, les autres négativement.

Exemple : un générateur de tension E = 12 V alimente deux résistors en série. Si la tension aux bornes du premier vaut U1 = 4,5 V, la loi des mailles donne E - U1 - U2 = 0, donc U2 = 7,5 V.

## 4. Méthode pour résoudre un circuit

1. Repérer les nœuds, les branches et les mailles.
2. Choisir un sens pour l'intensité dans chaque branche.
3. Écrire la loi des nœuds pour chaque nœud indépendant.
4. Écrire la loi des mailles pour chaque maille indépendante, en utilisant la loi d'Ohm U = R × I pour les résistors.
5. Résoudre le système d'équations. Une intensité négative signifie que le courant circule dans le sens opposé à celui choisi.
