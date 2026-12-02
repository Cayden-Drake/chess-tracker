import requests
from rich import print_json
from rich.pretty import pprint

def getChessProfile(username):
    header = {'User-Agent': "Chess Stat Tracker (caydog5297@gmail.com)"}

    profileData = requests.get(f'https://api.chess.com/pub/player/{username}', headers=header).json()
    monthlyGameArchives = requests.get(f'https://api.chess.com/pub/player/{username}/games/archives', headers=header).json()['archives']

    allGames = []

    for i in range(len(monthlyGameArchives)):
        oneMonthGames = requests.get(monthlyGameArchives[i], headers=header).json()
        allGames.append(oneMonthGames['games'])

    return profileData, monthlyGameArchives, allGames
        
def main():
    username = input("username: ")
    profileData, monthlyGameArchives, allGames = getChessProfile(username)
    breakpoint()
    pass


main()
