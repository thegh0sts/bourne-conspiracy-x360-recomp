// Made by tools/make_discord_strings.py from the game's XLAST and string tables: don't edit by hand.
#pragma once

namespace tbc::discord {

using Text = const char* const[6];  // English, German, French, Spanish, Italian, Russian

// kPresenceModes: the presence modes (X_CONTEXT_PRESENCE), by value; English, German, French, Spanish, Italian, Russian.
inline constexpr Text kPresenceModes[] = {
    {"Idle", "Untätig", "Inactif", "En espera", "Inattivo", "Бездействует"},
    {"{c1} {c0}", "{c1} {c0}", "{c1} {c0}", "{c1} {c0}", "{c1} {c0}", "{c1} {c0}"},
};

// kDifficulties: context 0, GAME_DIFFICULTY ({c0}), by value; English, German, French, Spanish, Italian, Russian.
inline constexpr Text kDifficulties[] = {
    {"on Trainee", "auf Rekrut", "en Stagiaire", "como Recluta", "in Principiante", "Уровень сложности \"Стажер\""},
    {"on Agent", "auf Agent", "en Agent", "como Agente", "in Agente", "Уровень сложности \"Агент\""},
    {"on Assassin", "auf Attentäter", "en Assassin", "como Asesino", "in Assassino", "Уровень сложности \"Профессионал\""},
    {"", "", "", "", "", ""},
};

// kLevels: context 1, GAME_LEVEL ({c1}), by value; English, German, French, Spanish, Italian, Russian.
inline constexpr Text kLevels[] = {
    {"Menus", "Menüs", "Menus", "Menús", "Menu", "Меню"},
    {"Dangerous Beginning", "Gefährlicher Anfang", "Début dangereux", "Comienzo peligroso", "Inizio pericoloso", "Опасное начало"},
    {"Shipyard Infiltration", "Sabotage der Werft", "Infiltrer le chantier naval", "Infiltración en astillero", "Nel cantiere navale", "Проникновение"},
    {"Assassinate Wombosi", "Attentat auf Wombosi", "Assassiner Wombosi", "Asesinar a Wombosi", "Uccidi Wombosi", "Убить Вамбоси"},
    {"Eliminate Divandelen", "Divandelen eliminieren", "Eliminer Divandelen", "Eliminar a Divandelen", "Elimina Divandelen", "Смерть Диванделена"},
    {"Escape the Embassy", "Flucht aus Botschaft", "Fuite de l'ambassade", "Escapar de la embajada", "Fuga dall'ambasciata", "Посольство"},
    {"Silence Rurik", "Rurik ausschalten", "Réduire Rurik au silence", "Silenciar a Rurik", "Elimina Rurik", "Ликвидация Рюрика"},
    {"Castel Fight", "Kampf mit Castel", "Combat de Castel", "Lucha contra Castel", "Combattimento con Castel", "Полет Кастеля"},
    {"Paris Chase", "Jagd durch Paris", "Poursuite à Paris", "Persecución en París", "Inseguimento a Parigi", "Погоня в Париже"},
    {"Disarm Renard", "Renard entwaffnen", "Désarmer Renard", "Desarmar a Renard", "Disarma Renard", "Торговец оружием"},
    {"Survive the Professor", "Professor überleben", "Survivre au professeur", "Sobrevivir al profesor", "Sfuggi al professore", "Профессор"},
    {"Treadstone Safehouse", "Treadstone-Versteck", "Planque de Treadstone", "Piso franco de Treadstone", "Sede di Treadstone", "Тредстоун"},
};

}  // namespace tbc::discord
