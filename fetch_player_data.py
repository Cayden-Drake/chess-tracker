import io
import sqlite3
import time
from datetime import datetime, timezone

import chess.pgn
import requests


header = {'User-Agent': "Chess Stat Tracker (caydog5297@gmail.com)"}

def initializeDatabase():

    """
    Create the database and required tables if they do not exist.
    """

    with sqlite3.connect("chess.db") as con, open("create_tables.sql", encoding="utf-8") as file:
        con.executescript(file.read())

    con.close()

def fetchProfile(username):

    """
    Fetch a Chess.com profile and its monthly game archive URLs.

    Args:
        username (str): Chess.com username.

    Returns:
        tuple: Profile dictionary and list of monthly archive URLs.
    """

    profileData = requests.get(f'https://api.chess.com/pub/player/{username}', headers=header).json()
    monthlyGameArchives = requests.get(f'https://api.chess.com/pub/player/{username}/games/archives', headers=header).json()['archives']

    return profileData, monthlyGameArchives


def fetchGamesFromArchives(monthlyGameArchives):

    """
    Download games from the supplied monthly archives.

    Args:
        monthlyGameArchives (list): Monthly archive URLs.

    Returns:
        list: Flat list of game dictionaries.
    """

    allGames = []

    for archive in monthlyGameArchives:
        monthlyGames = requests.get(archive, headers=header).json()
        allGames.extend(monthlyGames['games'])

    return allGames


def importNewProfileIntoSQL(profileData):

    """
    Insert a new player profile into the database.

    Args:
        profileData (dict): Player profile returned by the Chess.com API.
    """

    with sqlite3.connect("chess.db") as con:
        con.execute("""
            INSERT INTO profiles (profileID, username, profileURL)
            VALUES (?, ?, ?)
        """, (profileData['player_id'], profileData['username'], profileData['url']))

    con.close()


def filterMonthlyArchives(monthlyGameArchives, playerID):

    """
    Filter monthly archives based on the player's last query timestamp.

    Retain the last queried month and all subsequent months.
    Assumes archive URLs are sorted chronologically.

    Args:
        monthlyGameArchives (list): Monthly archive URLs.
        playerID (int): Unique Chess.com player identifier.

    Returns:
        list: Archive URLs requiring retrieval.
    """

    con = sqlite3.connect("chess.db")
    timestamp = con.execute("SELECT lastProfileQueryFromAPI FROM profiles WHERE profileID = ?", (playerID,)).fetchone()[0]
    con.close()

    if timestamp is None:
        return monthlyGameArchives

    cutoffMonth = datetime.fromtimestamp(timestamp, timezone.utc).strftime("%Y/%m")
    filteredArchives = []

    for archive in reversed(monthlyGameArchives):
        archiveMonth = archive[-7:]

        if archiveMonth < cutoffMonth:
            break

        filteredArchives.append(archive)

    return filteredArchives[::-1]


def updateLastQuery(playerID):

    """
    Record the current Unix timestamp for a player's last import.

    Args:
        playerID (int): Unique Chess.com player identifier.
    """

    with sqlite3.connect("chess.db") as con:
        con.execute("""
            UPDATE profiles
            SET lastProfileQueryFromAPI = ?
            WHERE profileID = ?
        """, (int(time.time()), playerID))

    con.close()


def importGamesIntoSQL(allGames, playerID):

    """
    Extract PGN data and batch insert games into the database.

    Skip games whose unique identifiers already exist.

    Args:
        allGames (list): Game dictionaries from the Chess.com API.
        playerID (int): Unique Chess.com player identifier.

    Note:
        GenAI provided substantial assistance with the list comprehension
        and PGN processing using the python-chess library.
    """
    
    rows = [
        (
            game['uuid'], playerID, game['url'], game['time_class'],
            headers.get('UTCDate'),
            headers.get('UTCTime'),
            headers.get('EndTime'),
            headers.get('TimeControl'),
            headers.get('Result'),
            game['pgn'].split('\n\n', 1)[-1].strip()
        )
        for game in allGames
        for headers in [chess.pgn.read_headers(io.StringIO(game['pgn']))]
    ]

    with sqlite3.connect("chess.db") as con:
        con.executemany("""
            INSERT INTO gamesList (
                gameID, profileID, gameURL, timeClass, pgnDate,
                pgnStartTime, pgnEndTime, pgnTimeControl,
                pgnGameEndResult, pgnMoves
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(gameID) DO NOTHING
        """, rows)

    con.close()


def importProfileUpdatesIntoSQL(profileData):

    """
    Update an existing player's username and profile URL.

    Args:
        profileData (dict): Updated profile from the Chess.com API.
    """

    with sqlite3.connect("chess.db") as con:
        con.execute("""
            UPDATE profiles
            SET username = ?, profileURL = ?
            WHERE profileID = ?
        """, (profileData['username'], profileData['url'], profileData['player_id']))

    con.close()


def profileIdentifierInSQL(playerID):

    """
    Check whether a player exists in the database.

    Args:
        playerID (int): Unique Chess.com player identifier.

    Returns:
        tuple or None: (1,) if the player exists, otherwise None.
    """

    con = sqlite3.connect("chess.db")
    result = con.execute("SELECT 1 FROM profiles WHERE profileID = ?", (playerID,)).fetchone()
    con.close()

    return result


def main():

    """
    Initialize the database and coordinate profile and game imports.
    """

    initializeDatabase()

    username = input("username: ").strip().lower()
    profileData, monthlyGameArchives = fetchProfile(username)
    playerID = profileData['player_id']

    # Avoid API calls for previously imported monthly archives.
    if profileIdentifierInSQL(playerID):
        importProfileUpdatesIntoSQL(profileData)
        monthlyGameArchives = filterMonthlyArchives(monthlyGameArchives, playerID)
    else:
        importNewProfileIntoSQL(profileData)

    allGames = fetchGamesFromArchives(monthlyGameArchives)

    # Exclude chess variants using the API rules field.
    # GenAI wrote this list comprehension.
    allGames = [game for game in allGames if game['rules'] == 'chess']

    importGamesIntoSQL(allGames, playerID)
    updateLastQuery(playerID)
    print('finished')


main()
