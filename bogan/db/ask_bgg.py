import time
from xml.parsers.expat import ExpatError

import requests
import xmltodict
from requests.exceptions import ChunkedEncodingError, RequestException

from bogan.config import (
    BGG_BASE_URL,
    DB_BGG_BEARER_TOKEN,
    ENCODING,
    TAG2LIST_BOARDGAME,
    TAG2LIST_PLAY,
)
from bogan.db.models import Boardgame
from bogan.utils import Logger, nested_get

# Add Logging
logger = Logger().setup_logger(__file__)


class BGGApiError(RuntimeError):
    """BGG-API war nach allen Versuchen nicht erreichbar oder lieferte keine gültige Antwort."""


def bgg_api_call_get(
    endpoint: str, parameter: dict, nested_paras: list | None = None, tag2list: tuple = {}, repeat: int = 3
) -> dict | list[dict]:
    """Create specific api call on bgg and convert xml to dictionary

    Raises:
        BGGApiError: wenn nach `repeat` Versuchen keine erfolgreiche Antwort kam. Fehler dürfen nicht
            als leeres Ergebnis zurückgegeben werden, sonst hält update_db sie für gelöschte Partien.
    """

    if nested_paras is None:
        nested_paras = []

    headers = {
        'Authorization': f'Bearer {DB_BGG_BEARER_TOKEN}'
    }
    url = f'{BGG_BASE_URL}/{endpoint}'
    last_error = ""

    for i in range(repeat):
        try:
            resp = requests.get(url, params=parameter, headers=headers, timeout=10)
            if resp.ok:
                tmp_convert = xmltodict.parse(resp.text, encoding=ENCODING, force_list=tag2list)
                logger.info(f"BGG API Call on URL: {resp.url}, with parameter:{parameter}")
                return nested_get(tmp_convert, nested_paras)
            last_error = f"Status code {resp.status_code}"
        except (ChunkedEncodingError, RequestException, ExpatError) as e:
            last_error = f"{type(e).__name__}: {e}"

        logger.info(f"Try {i+1}/{repeat} for URL: {url}, parameter: {parameter}, Error: {last_error}")
        if i + 1 < repeat:
            time.sleep(2 * (i + 1))

    raise BGGApiError(f"BGG API Call fehlgeschlagen: {url}, parameter: {parameter}, letzter Fehler: {last_error}")


def search_boardgame(search: str) -> list[Boardgame]:
    endpoint = "search"
    para = {"type": "boardgame", "query": search}
    bg_infos_list: list[Boardgame] = []
    # Check search not empty
    if not search:
        return []

    raw_json = bgg_api_call_get(endpoint, para, tag2list=TAG2LIST_BOARDGAME, nested_paras=["items", "item"])

    # if not empty or None
    if raw_json:
        # get ids
        ids = []
        names = []
        for item in raw_json:
            ids.append(str(item.get("@id")))

            name = nested_get(item, ["name", 0, "@value"])
            name_is_primary = nested_get(item, ["name", 0, "@value"]) == "primary"
            names.append((name, name_is_primary))

        # convert ids to correct format
        # ids_string = ",".join(ids)

        # get stats for boardgame
        bg_infos_list = ask_boardgame(ids, names=names)

    return bg_infos_list


def ask_boardgame(ids: str | list[str], names: list[tuple[str, bool]] | None = None) -> list[Boardgame]:
    """Get stats from specific boardgame

    Args:
        id (str, list):     all boardgame ids as list
                            or one id a str

    Returns:
        list[Boardgame]:    Boardgame object, with values.
                            extended information about all stats, for example take a look here:
                            https://boardgamegeek.com/xmlapi2/thing?id=251247&stats=1 (items/item will be removed)
    """

    def split_list(input_list, chunk_size=15):
        """
        Teilt eine Liste in mehrere Listen mit maximal 'chunk_size' Einträgen.

        :param input_list: Die Liste, die aufgeteilt werden soll.
        :param chunk_size: Die maximale Anzahl der Einträge pro Liste (Standard: 20).
        :return: Eine Liste von Listen mit jeweils maximal 'chunk_size' Einträgen.
        """
        # Erzeuge Teil-Listen mit der angegebenen Größe
        return [input_list[i : i + chunk_size] for i in range(0, len(input_list), chunk_size)]

    # Convert all types into a list with length 1 and as str
    if not isinstance(ids, list):
        ids = [str(ids)]
    else:
        ids = [str(id_) for id_ in ids]

    # Split the ids list into chunks of 20
    chunked_ids = split_list(ids, chunk_size=20)

    endpoint = "thing"
    bg_results = []

    # Process each chunk of ids
    for chunk in chunked_ids:
        # Convert list to comma separated string
        ids_chunk = ",".join(chunk)
        len_chunk = len(chunk)

        para = {"stats": 1, "id": ids_chunk}

        # Get Request as json
        raw_json = bgg_api_call_get(endpoint, para, nested_paras=["items", "item"], tag2list=TAG2LIST_BOARDGAME)
        if raw_json is None:
            raise BGGApiError(f"BGG lieferte keine Spieldaten für IDs {ids_chunk}.")

        # Check that for all Ids games are found; otherwise, set names to None
        if len_chunk != len(raw_json):
            logger.info(
                f"Es konnte nicht für alle Ids {ids_chunk} ein Eintrag gefunden werden, bitte überprüfe die Ids! -> names=None"
            )
            names = None

        if raw_json:
            # Validate that raw_json list is the same length as the names list
            if names is not None and len_chunk != len(names):
                raise ValueError("Names muss None sein oder die gleiche Länge wie Ids haben")

            # Create Boardgame List
            for i, bg_stat in enumerate(raw_json):
                # Name anpassen, wenn gesetzt
                if names:
                    bg_results.append(Boardgame().from_bgg(bg_stat, name=names[i]))
                else:
                    bg_results.append(Boardgame().from_bgg(bg_stat))

    return bg_results


def ask_games_from(user: str) -> list:
    """Erhalte alle gespielten Partien eines Users aus Boardgamegeek (seitenweise, max. 100 pro Seite)

    Args:
        user (str): Username in BGG

    Raises:
        BGGApiError: wenn eine Seite nicht geladen werden konnte (kein Teilergebnis!)

    Returns:
        list: Liste aller Partien als dict
    """
    endpoint = "plays"
    games = []
    page = 1

    # Eine leere Seite bedeutet "keine weiteren Partien"; Fehler werfen eine Exception
    while response := bgg_api_call_get(
        endpoint, {"username": user, "page": page}, nested_paras=["plays", "play"], tag2list=TAG2LIST_PLAY
    ):
        games.extend(response)
        page += 1

    return games
