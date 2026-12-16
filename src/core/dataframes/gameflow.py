from lcu_driver.connection import Connection
import os, pandas, sys
from typing import Any, Optional
wd: str = os.path.abspath(os.path.join(os.path.dirname(__file__), "../../..")).replace("\\", "/")
os.chdir(wd)
if not wd in sys.path:
    sys.path.append(wd) #确保在“src”文件夹的父级目录运行此代码（Make sure this program is run under the parent folder of the "src" folder）
from src.utils.logger import LogManager
from src.utils.patch import Patch
from src.utils.summoner import get_info
from src.utils.format import optimize_bool_display
from src.utils.webRequest import SGPSession
from src.core.config.const import BOT_UUID
from src.localization.languages.zh_CN import team_colors_int, krarities, augment_rarity, subteam_colors, positions
from src.core.config.headers import TFTGame_summary_header, champSelect_player_header, inGame_player_header, eog_playerstat_data_lol_header, eog_stat_data_tft_header, LoLGame_summary_header, LoLGame_summary_sgp_header
from src.core.dataframes.matchHistory import get_LoLGame_summary, get_game_summary_sgp, sort_LoLGame_summary, sort_LoLGame_summary_sgp, sort_TFTGame_summary

def isChampSelectSession(session: Any) -> bool:
    '''
    判断一个会话是否符合英雄选择阶段会话的格式。<br>Judge whether a session belongs to champ select.
    
    :param session: 会话数据。<br>Session data.
    :type session: Any
    :return: 该会话是否是一个英雄选择会话。<br>Whether this session is a champ select session.
    :rtype: bool
    '''
    return isinstance(session, dict) and all(key in session for key in ["actions", "allowBattleBoost", "allowDuplicatePicks", "allowLockedEvents", "allowRerolling", "allowSkinSelection", "allowSubsetChampionPicks", "bans", "benchChampions", "benchEnabled", "boostableSkinCount", "chatDetails", "counter", "disallowBanningTeammateHoveredChampions", "gameId", "hasSimultaneousBans", "hasSimultaneousPicks", "id", "isCustomGame", "isLegacyChampSelect", "isSpectating", "localPlayerCellId", "lockedEventIndex", "myTeam", "pickOrderSwaps", "positionSwaps", "queueId", "rerollsRemaining", "showQuitButton", "skipChampionSelect", "theirTeam", "timer", "trades"]) and all(map(lambda key: isinstance(session[key], list), ["actions", "benchChampions", "myTeam", "pickOrderSwaps", "positionSwaps", "theirTeam", "trades"])) and all(map(lambda key: isinstance(session[key], bool), ["allowBattleBoost", "allowDuplicatePicks", "allowLockedEvents", "allowPlayerPickSameChampion", "allowRerolling", "allowSkinSelection", "allowSubsetChampionPicks", "benchEnabled", "disallowBanningTeammateHoveredChampions", "hasSimultaneousBans", "hasSimultaneousPicks", "isCustomGame", "isLegacyChampSelect", "isSpectating", "showQuitButton", "skipChampionSelect"])) and all(map(lambda key: isinstance(session[key], dict), ["chatDetails", "timer"])) and all(map(lambda key: isinstance(session[key], int), ["boostableSkinCount", "counter", "gameId", "localPlayerCellId", "lockedEventIndex", "queueId", "rerollsRemaining"])) and all(map(lambda key: isinstance(session[key], str), ["id"]))

async def get_gameflow_phase(connection: Connection) -> str: #设计该函数的原因是通过“GET lol-gameflow/v1/gameflow-phase”获得的游戏状态不一定真实，特别是在调用“POST /lol-lobby/v1/lobby/custom/cancel-champ-select”之后（The reason why this function is designed is that the in-game status returned by the API "GET /lol-gameflow/v1/gameflow-phase" may be unreal, especially when "POST /lol-lobby/v1/lobby/custom/cancel-champ-select" is called）
    '''
    参考多个LCU接口来推断用户的真实游戏状态。<br>Infer the user's real gameflow phase by referring to multiple LCU endpoints.
    
    一般来说，该函数与`GET /lol-gameflow/v1/gameflow-phase`函数返回的内容相同。在用户使用过`POST /lol-lobby/v1/lobby/custom/cancel-champ-select`接口之后可能会有差别。<br>Basically, this function returns the same result as what `GET /lol-gameflow/v1/gameflow-phase` returns. After `POST /lol-lobby/v1/lobby/custom/cancel-champ-select` is used, they may be different.
    
    :param connection: 通过lcu-driver库创建的用于访问LCU API的连接对象。<br>A Connection object created through lcu-driver library, meant to access LCU API.
    :type connection: Connection
    :return: 用户的当前游戏状态。<br>The user's current gameflow phase.
    :rtype: str
    '''
    gameflow_phase: str = await (await connection.request("GET", "/lol-gameflow/v1/gameflow-phase")).json()
    if gameflow_phase in {"None", "Lobby", "Matchmaking"}:
        lobby_information: dict[str, Any] = await (await connection.request("GET", "/lol-lobby/v2/lobby")).json()
        search_info: dict[str, Any] = await (await connection.request("GET", "/lol-matchmaking/v1/search")).json()
        champ_select_session: dict[str, Any] = await (await connection.request("GET", "/lol-champ-select/v1/session")).json()
        champ_select_session_teamBuilder: dict[str, Any] = await (await connection.request("GET", "/lol-lobby-team-builder/champ-select/v1/session")).json()
        gameflow_session: dict[str, Any] = await (await connection.request("GET", "/lol-gameflow/v1/session")).json() #从2026赛季开始，在完成一局游戏后，通过“再来一局”进入小队并在进入下一局游戏之前，游戏会话不会更新。因此，本函数不再依赖游戏会话来判断主召唤师的游戏阶段（Starting from Season 2026, after the summoner finishes a game and clicks "PLAY AGAIN" button, before he enters the next game, gameflow session won't update. Therefore, this function no longer relies on this session to judge the main summoner's gameflow phase）
        inLobby: bool = not "errorCode" in lobby_information
        inQueue: bool = not "errorCode" in search_info and search_info["searchState"] == "Searching"
        inChampSelect: bool = not "errorCode" in champ_select_session or not "errorCode" in champ_select_session_teamBuilder
        # inGame: bool = not "errorCode" in gameflow_session
        if inChampSelect:
            gameflow_phase = "ChampSelect"
        # elif inGame and len(gameflow_session["gameData"]["playerChampionSelections"]) > 0:
        #     gameflow_phase = "Reconnect"
        elif inQueue:
            gameflow_phase = "Matchmaking"
        elif inLobby:
            gameflow_phase = "Lobby"
    return gameflow_phase

async def get_champ_select_session(connection: Connection) -> dict[str, Any]: #设计该函数的原因是在创建随机自定义房间然后通过接口删除房间和匹配状态后，用户会仍然处于英雄选择阶段，但是无法在客户端内进行操作。这时，往往通过传统的接口获取不到英雄选择会话，而通过阵容匹配接口可以获取到。另一方面，传统自定义对局的英雄选择阶段无法通过阵容匹配接口获取其会话，不然清一色地用阵容匹配接口就完事了（The reason why this function is designed is that when the user creates an all random custom lobby, starts the champ select stage and then delete this lobby and the matchmaking state through API, the user is still in a champ select stage, but can't do anything through the client. In that case, the champ select session can't be obtained by the legacy endpoint, but can be obtained by the team-builder endpoint. On the other hand, the champ select session of a legacy custom game can't be obtained through the team-builder endpoint, or I would simply use that endpoint）
    '''
    通过调用传统和阵容匹配版英雄选择会话接口，来获取英雄选择会话信息。<br>Get the champ select session by calling both the legacy and the team-builder champ select session endpoints.
    
    :param connection: 通过lcu-driver库创建的用于访问LCU API的连接对象。<br>A Connection object created through lcu-driver library, meant to access LCU API.
    :type connection: Connection
    :return: 英雄选择会话。<br>Champ select session.
    :rtype: str
    '''
    champ_select_session: dict[str, Any] = await (await connection.request("GET", "/lol-lobby-team-builder/champ-select/v1/session")).json()
    if "errorCode" in champ_select_session and champ_select_session["httpStatus"] == 404 and champ_select_session["message"] == "No champ select session in progress.":
        champ_select_session = await (await connection.request("GET", "/lol-champ-select/v1/session")).json()
    return champ_select_session

async def update_champ_select_session(connection: Connection, old_session: dict[str, Any], force_update: bool = False, max_retry: Optional[int] = None) -> dict[str, Any]:
    '''
    更新英雄选择会话。<br>Update the champ select session.
    
    :param connection: 通过lcu-driver库创建的用于访问LCU API的连接对象。<br>A Connection object created through lcu-driver library, meant to access LCU API.
    :type connection: Connection
    :param old_session: 旧的英雄选择会话。<br>The old champ select session.<br>如果旧的会话是异常会话，则直接返回，因为没有更新的必要。<br>If the old session is an error session, then it'll be directly returned, for there's no need to update it.
    :type old_session: dict[str, Any]
    :param force_update: 是否通过交换两个召唤师技能的顺序来强制更新英雄选择会话。默认为假。<br>Whether to force the champ select session to update by swapping the order of two summoner spells. False by default.
    :type force_update: bool
    :param max_retry: 最大尝试次数。如果未指定，则始终尝试更新。<br>The limit of attempts. If unspecified, the function will insist on updating.
    :type max_retry: int
    :return: 新的英雄选择会话，或者旧的异常会话。<br>The new champ select session or an old error session.
    :rtype: dict[str, Any]
    '''
    if "errorCode" in old_session:
        return old_session
    if force_update:
        mySelection: dict[str, int] = await (await connection.request("GET", "/lol-champ-select/v1/session/my-selection")).json()
        body: dict[str, int] = {"spell1Id": mySelection["spell2Id"], "spell2Id": mySelection["spell1Id"]}
        response: Optional[dict[str, Any]] = await (await connection.request("PATCH", "/lol-champ-select/v1/session/my-selection", data = body)).json() #通过更新召唤师技能来更新英雄选择会话（Update the champ select session by updating the summoner spells）
        body = {"spell1Id": mySelection["spell1Id"], "spell2Id": mySelection["spell2Id"]}
        response: Optional[dict[str, Any]] = await (await connection.request("PATCH", "/lol-champ-select/v1/session/my-selection", data = body)).json() #还原召唤师技能顺序（Restore the original order of summoner spells）
        count: int = 0 #尝试次数（Number of attempts）
        while True:
            count += 1
            new_session: dict[str, Any] = await (await connection.request("GET", "/lol-champ-select/v1/session")).json()
            if new_session != old_session or max_retry != None and count > max_retry:
                break
    else:
        new_session: dict[str, Any] = await (await connection.request("GET", "/lol-champ-select/v1/session")).json()
    return new_session

async def get_champSelect_localPlayer(connection: Connection, current_puuid: str) -> dict[str, Any]: #已弃用（Deprecated）
    '''
    从英雄选择会话中提取当前玩家的信息。<br>Get the information of the current player from the champ select session.
    
    :param connection: 通过lcu-driver库创建的用于访问LCU API的连接对象。<br>A Connection object created through lcu-driver library, meant to access LCU API.
    :type connection: Connection
    :param current_puuid: 当前召唤师的玩家通用唯一识别码。<br>Puuid of the current summoner.
    :type current_puuid: str
    :return: 当前玩家的英雄选择信息。<br>Champ select information of the current summoner.
    :rtype: dict[str, Any]
    '''
    champ_select_session: dict[str, Any] = await get_champ_select_session(connection)
    players: list[dict[str, Any]] = champ_select_session["myTeam"] + champ_select_session["theirTeam"]
    for player in players:
        if player["puuid"] == current_puuid:
            return player
    else:
        return {}

async def get_champSelect_player(connection: Connection, cellId: Optional[int] = None) -> dict[str, Any]:
    '''
    从英雄选择会话中提取某个槽位的玩家信息。需在线使用。<br>Get the information of a player with some `cellId` from the champ select session. Need to be called online.
    
    :param connection: 通过lcu-driver库创建的用于访问LCU API的连接对象。<br>A Connection object created through lcu-driver library, meant to access LCU API.
    :type connection: Connection
    :param cellId: 待提取信息的玩家的槽位序号。<br>The cellId of the player to extract the information.<br>如果不指定，则默认获取用户自己的信息。<br>If unspecified, the function will return the information of the user itself.
    :type cellId: int
    :return: 指定槽位序号的玩家信息。<br>Information of the player with specified `cellId`.
    :rtype: dict[str, Any]
    '''
    champ_select_session: dict[str, Any] = await get_champ_select_session(connection)
    if "errorCode" in champ_select_session:
        return {}
    else:
        #参数预处理（Parameter pre-process）
        if cellId == None:
            cellId = champ_select_session["localPlayerCellId"]
        return extract_champSelect_player(champ_select_session, cellId = cellId)

def extract_champSelect_player(champ_select_session: dict[str, Any], cellId: Optional[int] = None) -> dict[str, Any]:
    '''
    从英雄选择会话中提取某个槽位的玩家信息。离线使用。<br>Get the information of a player with some `cellId` from the champ select session. For offline use.
    
    :param champ_select_session: 英雄选择会话。<br>Champ select session.
    :type champ_select_session: dict[str, Any]
    :param cellId: 待提取信息的玩家的槽位序号。<br>The cellId of the player to extract the information.<br>如果不指定，则默认获取用户自己的信息。<br>If unspecified, the function will return the information of the user itself.
    :type cellId: int
    :return: 指定槽位序号的玩家信息。<br>Information of the player with specified `cellId`.
    :rtype: dict[str, Any]
    '''
    #参数预处理（Parameter pre-process）
    if cellId == None:
        cellId = champ_select_session["localPlayerCellId"]
    players: list[dict[str, Any]] = champ_select_session["myTeam"] + champ_select_session["theirTeam"]
    player_cellId_map: dict[int, dict[str, Any]] = {player["cellId"]: player for player in players}
    if cellId in player_cellId_map:
        return player_cellId_map[cellId]
    else:
        return {}

async def get_champSelect_actions(connection: Connection, cellId: Optional[int] = None) -> list[dict[str, Any]]:
    '''
    从英雄选择会话中提取某个槽位的玩家动作。需在线使用。<br>Get the actions of a player with some `cellId` from the champ select sesion. Need to be called online.
    
    :param connection: 通过lcu-driver库创建的用于访问LCU API的连接对象。<br>A Connection object created through lcu-driver library, meant to access LCU API.
    :type connection: Connection
    :param cellId: 待提取动作的玩家的槽位序号。<br>The cellId of the player to extract the action.<br>如果不指定，则默认获取用户自己的动作。<br>If unspecified, the function will return the action of the user itself.
    :type cellId: int
    :return: 指定槽位序号的玩家动作。<br>Action of the player with specified `cellId`.
    :rtype: list[dict[str, Any]]
    '''
    champ_select_session: dict[str, Any] = await get_champ_select_session(connection)
    if "errorCode" in champ_select_session:
        return []
    else:
        #参数预处理（Parameter pre-process）
        if cellId == None:
            cellId = champ_select_session["localPlayerCellId"]
        return extract_champSelect_actions(champ_select_session, cellId = cellId)

async def get_champSelect_action(connection: Connection, cellId: Optional[int] = None) -> dict[str, Any]:
    '''
    从英雄选择会话中提取某个槽位的玩家的**当前**动作。需在线使用。<br>Get the **current** action of a player with some `cellId` from the champ select sesion. Need to be called online.
    
    一个玩家的动作列表中**第一个未完成**的动作视为该玩家的当前动作。<br>The **first incomplete** action of a player is regarded as this player's current action.
    
    :param connection: 通过lcu-driver库创建的用于访问LCU API的连接对象。<br>A Connection object created through lcu-driver library, meant to access LCU API.
    :type connection: Connection
    :param cellId: 待提取动作的玩家的槽位序号。<br>The cellId of the player to extract the action.<br>如果不指定，则默认获取用户自己的动作。<br>If unspecified, the function will return the action of the user itself.
    :type cellId: int
    :return: 指定槽位序号的玩家的当前动作。<br>Current action of the player with specified `cellId`.
    :rtype: dict[str, Any]
    '''
    champ_select_session: dict[str, Any] = await get_champ_select_session(connection)
    if "errorCode" in champ_select_session:
        return {}
    else:
        #参数预处理（Parameter pre-process）
        if cellId == None:
            cellId = champ_select_session["localPlayerCellId"]
        actions: list[dict[str, Any]] = extract_champSelect_actions(champ_select_session, cellId = cellId)
        current_action: dict[str, Any] = {}
        if len(actions) > 0:
            for action in actions:
                if not action["completed"]:
                    current_action = action
                    break
        return current_action #如果都完成，则返回最后一个动作（If all actions are completed, the return the last action）

def extract_champSelect_actions(champ_select_session: dict[str, Any], cellId: Optional[int] = None) -> list[dict[str, Any]]:
    '''
    从英雄选择会话中提取某个槽位的玩家动作。离线使用。<br>Get the actions of a player with some `cellId` from the champ select session. For offline use.
    
    :param champ_select_session: 英雄选择会话。<br>Champ select session.
    :type champ_select_session: dict[str, Any]
    :param cellId: 待提取动作的玩家的槽位序号。<br>The cellId of the player to extract the action.<br>如果不指定，则默认获取用户自己的动作。<br>If unspecified, the function will return the action of the user itself.
    :type cellId: int
    :return: 指定槽位序号的玩家动作。<br>Actions of the player with specified `cellId`.
    :rtype: list[dict[str, Any]]
    '''
    if cellId == None:
        cellId = champ_select_session["localPlayerCellId"]
    actionList: list[dict[str, Any]] = [action for stage in champ_select_session["actions"] for action in stage]
    return list(filter(lambda x: x["actorCellId"] == cellId, actionList))

async def sort_ChampSelect_players(connection: Connection, champ_select_session: dict[str, Any], LoLChampions: dict[int, dict[str, Any]], championSkins: dict[int, dict[str, Any]], spells: dict[int, dict[str, Any]], wardSkins: dict[int, dict[str, Any]], playerMode: int = 1, skipBot: bool = True, infos: Optional[dict[str, dict[str, Any]]] = None, log: Optional[LogManager] = None, verbose: bool = True) -> pandas.DataFrame: #以下代码来自聊天服务脚本（The following code come from Customized Program 16）
    '''
    将英雄选择会话中的玩家信息整理形成一个表格。<br>Organize the player information in a champ select session into a dataframe.
    
    :param connection: 通过lcu-driver库创建的用于访问LCU API的连接对象。<br>A Connection object created through lcu-driver library, meant to access LCU API.
    :type connection: Connection
    :param champ_select_session: 英雄选择会话。<br>A champ select session.
    :type champ_select_session: dict[str, Any]
    :param LoLChampions: 整理后的英雄数据资源。键是英雄序号，值是英雄信息字典。<br>Organized champion data resource. Each key is a championId, and each value is a champion information dictionary.
    
        原始英雄数据资源可通过以下链接获取：<br>The raw champion data resource can be obtained through the following links:
        - https://raw.communitydragon.org/pbe/plugins/rcp-be-lol-game-data/global/default/v1/champion-summary.json
        - https://raw.communitydragon.org/pbe/plugins/rcp-be-lol-game-data/global/default/v1/champions/{championId}.json
        
        也可以通过以下LCU接口获取：<br>It can also be obtained from the following LCU endpoints:
        - `GET /lol-game-data/assets/v1/champion-summary.json`
        - `GET /lol-game-data/assets/v1/champions/{championId}.json`
        - `GET /lol-champions/v1/inventories/{summonerId}/champions`
    :type LoLChampions: dict[int, dict[str, Any]]
    :param championSkins: 整理后的英雄皮肤数据资源。键是皮肤序号，值是皮肤信息字典。<br>Organized champion skin data resource. Each key is a skinId, and each value is a skin information dictionary.
    
        原始英雄皮肤数据资源可通过以下链接获取：<br>The raw champion skin data resource can be obtained through the following link:
        - https://raw.communitydragon.org/pbe/plugins/rcp-be-lol-game-data/global/default/v1/skins.json
        
        也可以通过以下LCU接口获取：<br>It can also be obtained from the following LCU endpoints:
        - `GET /lol-game-data/assets/v1/skins.json`
        - `GET /lol-champions/v1/inventories/{summonerId}/champions`
    :type championSkins: dict[int, dict[str, Any]]
    :param spells: 整理后的召唤师技能数据资源。键是召唤师技能序号，值是召唤师技能信息字典。<br>Organized summoner spell data resource. Each key is a spellId, and each value is a summoner spell information dictionary.
    
        原始召唤师技能数据资源可通过以下链接获取：<br>The raw summoner spell data resource can be obtained through the following link:
        - https://raw.communitydragon.org/pbe/plugins/rcp-be-lol-game-data/global/default/v1/summoner-spells.json
        
        也可以通过以下LCU接口获取：<br>It can also be obtained from the following LCU endpoint:
        - `GET /lol-game-data/assets/v1/summoner-spells.json`
    :type spells: dict[int, dict[str, Any]]
    :param wardSkins: 整理后的饰品皮肤数据资源。键是皮肤序号，值是皮肤信息字典。<br>Organized ward skin data resource. Each key is a skinId, and each value is a skin information dictionary.
    
        原始饰品皮肤数据资源可通过以下链接获取：<br>The raw ward skin data resource can be obtained through the following link:
        - https://raw.communitydragon.org/pbe/plugins/rcp-be-lol-game-data/global/default/v1/ward-skins.json
        
        也可以通过以下LCU接口获取：<br>It can also be obtained from the following LCU endpoint:
        - `GET /lol-game-data/assets/v1/ward-skins.json`
    :type wardSkins: dict[int, dict[str, Any]]
    :param playerMode: 玩家模式。有以下可选项。<br>Player mode. Here're several options available.
    
        - 1: （☆）所有玩家。<br>All players.
        - 2: 仅队友。<br>Teammates only.
        - 3: 仅对手。<br>Opponents only.
        - 4: 无。<br>None.
    :type playerMode: int
    :param skipBot: 是否跳过电脑玩家的整理。默认为是。<br>Whether to skip organizing bot champion data. True by default.
    :type skipBot: bool
    :param infos: 召唤师信息缓存字典。键是玩家通用唯一识别码，值是召唤师信息字典。<br>Summoner information cache dictionary. Each key is a puuid, and each value is a summoner information dictionary.
    :type infos: dict[str, dict[str, Any]]
    :param log: 日志管理对象。如果未指定，则使用传统的输入和打印函数。<br>A LogManager object. If unspecified, traditional `input` and `print` functions will be used instead.
    :type log: LogManager
    :param verbose: 日志管理对象的`logPrint`方法的参数之一，表示是否开启终端输出。如果值为真，则在终端输出提示，否则只输出到日志中。默认为真。<br>One of parameters of `logPrint` method of a LogManager object, which means whether to enable terminal output. If the value is True, hints will be printed into terminal, otherwise they'll only be output to log. True by default.
    :type verbose: bool
    :return: 英雄选择阶段的玩家数据框。<br>Player dataframe in the champ select stage.
    :rtype: pandas.DataFrame
    '''
    if infos == None:
        infos = {}
    if log == None:
        log = LogManager()
    logPrint = log.logPrint
    champSelect_player_header_keys: list[str] = list(champSelect_player_header.keys())
    champSelect_player_data: dict[str, list[Any]] = {key: [] for key in champSelect_player_header_keys}
    #格式校验（Format verification）
    if isChampSelectSession(champ_select_session):
        #所需数据初始化（Initialization of needed data）
        if playerMode == 1:
            players: list[dict[str, Any]] = champ_select_session["myTeam"] + champ_select_session["theirTeam"]
        elif playerMode == 2:
            players = champ_select_session["myTeam"]
        elif playerMode == 3:
            players = champ_select_session["theirTeam"]
        else:
            players = []
        #数据整理核心部分（Data assignment - core part）
        for player in players:
            if player["isHumanoid"] and skipBot:
                continue
            player_info: dict[str, Any] = {}
            if not player["isHumanoid"] and player["nameVisibilityType"] != "HIDDEN":
                player_info_recapture: int = 0
                player_info: dict[str, Any] = await get_info(connection, player["puuid"], infos = infos)
                while not player_info["info_got"] and player_info["body"]["httpStatus"] != 404 and player_info_recapture < 3:
                    logPrint(player_info["message"], verbose = verbose)
                    player_info_recapture += 1
                    logPrint("槽位序号为%d的玩家信息（玩家通用唯一识别码：%s）获取失败！正在第%d次尝试重新获取该玩家信息……\nInformation of player (puuid: %s, cellId: %d) capture failed! Recapturing this player's information ... Times tried: %d" %(player["cellId"], player["puuid"], player_info_recapture, player["puuid"], player["cellId"], player_info_recapture), verbose = verbose)
                    player_info = await get_info(connection, player["puuid"])
                if not player_info["info_got"]:
                    logPrint(player_info["message"], verbose = verbose)
                    logPrint("槽位序号为%d的玩家信息（玩家通用唯一识别码：%s）获取失败！\nInformation of player (puuid: %s, cellId: %d) capture failed!" %(player["cellId"], player["puuid"], player["puuid"], player["cellId"]), verbose = verbose)
            for i in range(len(champSelect_player_header_keys)):
                key: str = champSelect_player_header_keys[i]
                if i <= 22:
                    if i in {4, 5, 20}: #召唤师信息相关键（Summoner information-related keys）
                        to_append: Any = player[key] if player["nameVisibilityType"] == "HIDDEN" or player["isHumanoid"] else player_info["body"][key] if player_info["info_got"] else ""
                    else:
                        to_append = player[key]
                else:
                    if i == 23: #阵营名称（`team_color`）
                        to_append = team_colors_int[player["team"]]
                    elif i <= 25: #选用英雄相关键（Champion-related keys）
                        to_append = LoLChampions[player["championId"]][key.split()[1]] if player["championId"] in LoLChampions else ""
                    elif i <= 27: #声明英雄相关键（Champion pick intent-related keys）
                        to_append = LoLChampions[player["championPickIntent"]][key.split()[1]] if player["championPickIntent"] in LoLChampions else ""
                    elif i <= 37: #选用皮肤相关键（selected skin-related keys）
                        selectedSkinId = player["selectedSkinId"]
                        if selectedSkinId in championSkins and key.split()[1] in championSkins[selectedSkinId]:
                            if i == 35:
                                to_append = krarities[championSkins[selectedSkinId][key.split()[1]]]
                            else:
                                to_append = championSkins[selectedSkinId][key.split()[1]]
                        else:
                            to_append = ""
                    elif i <= 39: #召唤师技能1相关键（Summoner spell 1-related keys）
                        to_append = spells[player["spell1Id"]][key.split()[1]] if player["spell1Id"] in spells else ""
                    elif i <= 41: #召唤师技能2相关键（Summoner spell 2-related keys）
                        to_append = spells[player["spell2Id"]][key.split()[1]] if player["spell2Id"] in spells else ""
                    else: #饰品相关键（Ward-related keys）
                        if player["wardSkinId"] in wardSkins:
                            if i == 47:
                                to_append = wardSkins[player["wardSkinId"]]["rarities"][0]["rarity"]
                            else:
                                to_append = wardSkins[player["wardSkinId"]][key.split()[1]]
                        else:
                            to_append = ""
                champSelect_player_data[key].append(to_append)
    else:
        logPrint("英雄选择会话格式有误！将生成空表。\nChamp select session format error! An empty dataframe will be returned instead.", verbose = verbose)
    #数据框列序整理（Dataframe column ordering）
    champSelect_player_statistics_output_order: list[int] = [21, 23, 1, 4, 20, 5, 13, 19, 15, 10, 9, 8, 7, 0, 6, 2, 24, 25, 3, 26, 27, 17, 38, 39, 18, 40, 41, 16, 28, 29, 35, 30, 31, 32, 33, 34, 36, 37, 22, 42, 43, 47, 46, 44, 45, 14, 11, 12]
    champSelect_player_data_organized: dict[str, list[Any]] = {champSelect_player_header_keys[i]: champSelect_player_data[champSelect_player_header_keys[i]] for i in champSelect_player_statistics_output_order}
    champSelect_player_df: pandas.DataFrame = pandas.DataFrame(data = champSelect_player_data_organized)
    optimize_bool_display(champSelect_player_df)
    champSelect_player_df = pandas.concat([pandas.DataFrame([champSelect_player_header])[champSelect_player_df.columns], champSelect_player_df], ignore_index = True)
    return champSelect_player_df

async def sort_multiChampSelect_players(connection: Connection, sessions: list[dict[str, Any]], queues: dict[int, dict[str, Any]], LoLChampions: dict[int, dict[str, Any]], championSkins: dict[int, dict[str, Any]], spells: dict[int, dict[str, Any]], wardSkins: dict[int, dict[str, Any]], playerMode: int = 1, skipBot: bool = True, infos: Optional[dict[str, dict[str, Any]]] = None, log: Optional[LogManager] = None, verbose: bool = True) -> pandas.DataFrame:
    '''
    将多个英雄选择阶段中的玩家信息整合成表格。<br>Merge players in multiple champ select sessions into a dataframe.
    
    在合并的过程中会附加各英雄选择阶段的对局序号和游戏模式信息。<br>While dataframes are merged, queueId and game mode information will be added.
    
    :param connection: 通过lcu-driver库创建的用于访问LCU API的连接对象。<br>A Connection object created through lcu-driver library, meant to access LCU API.
    :type connection: Connection
    :param sessions: 英雄选择会话列表。<br>A list of champ select sessions.
    :type sessions: list[dict[str, Any]]
    :param queues: 整理后的队列数据资源。键是队列序号，值是游戏模式信息字典。<br>Organized queue data resource. Each key is a queueId, and each value is a game mode information dictionary.
    
        原始队列数据资源可通过以下链接获取：<br>The raw queue data resource can be obtained through the following link:
        - https://raw.communitydragon.org/pbe/plugins/rcp-be-lol-game-data/global/default/v1/queues.json
        
        也可以通过以下LCU接口获取：<br>It can also be obtained from the following LCU endpoint:
        - `GET /lol-game-data/assets/v1/queues.json`
    :type queues: dict[int, dict[str, Any]]
    :param LoLChampions: 整理后的英雄数据资源。键是英雄序号，值是英雄信息字典。<br>Organized champion data resource. Each key is a championId, and each value is a champion information dictionary.
    
        原始英雄数据资源可通过以下链接获取：<br>The raw champion data resource can be obtained through the following links:
        - https://raw.communitydragon.org/pbe/plugins/rcp-be-lol-game-data/global/default/v1/champion-summary.json
        - https://raw.communitydragon.org/pbe/plugins/rcp-be-lol-game-data/global/default/v1/champions/{championId}.json
        
        也可以通过以下LCU接口获取：<br>It can also be obtained from the following LCU endpoints:
        - `GET /lol-game-data/assets/v1/champion-summary.json`
        - `GET /lol-game-data/assets/v1/champions/{championId}.json`
        - `GET /lol-champions/v1/inventories/{summonerId}/champions`
    :type LoLChampions: dict[int, dict[str, Any]]
    :param championSkins: 整理后的英雄皮肤数据资源。键是皮肤序号，值是皮肤信息字典。<br>Organized champion skin data resource. Each key is a skinId, and each value is a skin information dictionary.
    
        原始英雄皮肤数据资源可通过以下链接获取：<br>The raw champion skin data resource can be obtained through the following link:
        - https://raw.communitydragon.org/pbe/plugins/rcp-be-lol-game-data/global/default/v1/skins.json
        
        也可以通过以下LCU接口获取：<br>It can also be obtained from the following LCU endpoints:
        - `GET /lol-game-data/assets/v1/skins.json`
        - `GET /lol-champions/v1/inventories/{summonerId}/champions`
    :type championSkins: dict[int, dict[str, Any]]
    :param spells: 整理后的召唤师技能数据资源。键是召唤师技能序号，值是召唤师技能信息字典。<br>Organized summoner spell data resource. Each key is a spellId, and each value is a summoner spell information dictionary.
    
        原始召唤师技能数据资源可通过以下链接获取：<br>The raw summoner spell data resource can be obtained through the following link:
        - https://raw.communitydragon.org/pbe/plugins/rcp-be-lol-game-data/global/default/v1/summoner-spells.json
        
        也可以通过以下LCU接口获取：<br>It can also be obtained from the following LCU endpoint:
        - `GET /lol-game-data/assets/v1/summoner-spells.json`
    :type spells: dict[int, dict[str, Any]]
    :param wardSkins: 整理后的饰品皮肤数据资源。键是皮肤序号，值是皮肤信息字典。<br>Organized ward skin data resource. Each key is a skinId, and each value is a skin information dictionary.
    
        原始饰品皮肤数据资源可通过以下链接获取：<br>The raw ward skin data resource can be obtained through the following link:
        - https://raw.communitydragon.org/pbe/plugins/rcp-be-lol-game-data/global/default/v1/ward-skins.json
        
        也可以通过以下LCU接口获取：<br>It can also be obtained from the following LCU endpoint:
        - `GET /lol-game-data/assets/v1/ward-skins.json`
    :type wardSkins: dict[int, dict[str, Any]]
    :param playerMode: 玩家模式。有以下可选项。<br>Player mode. Here're several options available.
    
        - 1: （☆）所有玩家。<br>All players.
        - 2: 仅队友。<br>Teammates only.
        - 3: 仅对手。<br>Opponents only.
        - 4: 无。<br>None.
    :type playerMode: int
    :param skipBot: 是否跳过电脑玩家的整理。默认为是。<br>Whether to skip organizing bot champion data. True by default.
    :type skipBot: bool
    :param infos: 召唤师信息缓存字典。键是玩家通用唯一识别码，值是召唤师信息字典。<br>Summoner information cache dictionary. Each key is a puuid, and each value is a summoner information dictionary.
    :type infos: dict[str, dict[str, Any]]
    :param log: 日志管理对象。如果未指定，则使用传统的输入和打印函数。<br>A LogManager object. If unspecified, traditional `input` and `print` functions will be used instead.
    :type log: LogManager
    :param verbose: 日志管理对象的`logPrint`方法的参数之一，表示是否开启终端输出。如果值为真，则在终端输出提示，否则只输出到日志中。默认为真。<br>One of parameters of `logPrint` method of a LogManager object, which means whether to enable terminal output. If the value is True, hints will be printed into terminal, otherwise they'll only be output to log. True by default.
    :type verbose: bool
    :return: 汇总多个英雄选择阶段得到的玩家数据框。<br>Player dataframe gathered from multiple champ select stages.
    :rtype: pandas.DataFrame
    '''
    if infos == None:
        infos = {}
    if log == None:
        log = LogManager()
    logPrint = log.logPrint
    champSelect_player_statistics_output_order: list[int] = [21, 23, 1, 4, 20, 5, 13, 19, 15, 10, 9, 8, 7, 0, 6, 2, 24, 25, 3, 26, 27, 17, 38, 39, 18, 40, 41, 16, 28, 29, 35, 30, 31, 32, 33, 34, 36, 37, 22, 42, 43, 47, 46, 44, 45, 14, 11, 12]
    error_count: int = 0
    if isinstance(sessions, list):
        champSelect_player_dfs: list[pandas.DataFrame] = []
        for champ_select_session in sessions:
            if isChampSelectSession(champ_select_session):
                champSelect_player_df: pandas.DataFrame = await sort_ChampSelect_players(connection, champ_select_session, LoLChampions, championSkins, spells, wardSkins, playerMode = playerMode, skipBot = skipBot, infos = infos, log = log, verbose = verbose)
                matchId: int = champ_select_session["gameId"]
                queueId: int = champ_select_session["queueId"]
                gameModeName: str = queues[queueId]["name"] if queueId in queues else ""
                champSelect_metaDf: pandas.DataFrame = pandas.DataFrame(data = {"gameId": ["对局序号"] + (len(champSelect_player_df) - 1) * [matchId], "queueId": ["队列序号"] + (len(champSelect_player_df) - 1) * [queueId], "gameModeName": ["游戏模式名称"] + (len(champSelect_player_df) - 1) * [gameModeName]})
                champSelect_player_df = pandas.concat([champSelect_metaDf, champSelect_player_df], axis = 1)
                champSelect_player_dfs.append(champSelect_player_df)
            else:
                error_count += 1
        if len(champSelect_player_dfs) > 0:
            if error_count > 0:
                logPrint(f"警告：检测到{error_count}个格式不正确的会话。\nWarning: {error_count} invalid sessions detected.")
            multiChampSelect_player_df: pandas.DataFrame = pandas.concat([champSelect_player_dfs[0].iloc[:1, :]] + list(map(lambda df: df.iloc[1:, :], champSelect_player_dfs)), ignore_index = True)
        else:
            logPrint("未检测到有效会话。程序将返回空表。\nNo valid session detected. An empty table will be returned instead.")
            multiChampSelect_player_df = pandas.DataFrame(champSelect_player_header, index = [0]).iloc[:, champSelect_player_statistics_output_order]
            champSelect_metaDf = pandas.DataFrame(data = {"gameId": ["对局序号"], "queueId": ["队列序号"], "gameModeName": ["游戏模式名称"]})
            multiChampSelect_player_df = pandas.concat([champSelect_metaDf, multiChampSelect_player_df], axis = 1)
    else:
        logPrint("会话列表格式错误。程序将返回空表。\nSession list format error. An empty table will be returned instead.")
        multiChampSelect_player_df = pandas.DataFrame(champSelect_player_header, index = [0]).iloc[:, champSelect_player_statistics_output_order]
        champSelect_metaDf = pandas.DataFrame(data = {"gameId": ["对局序号"], "queueId": ["队列序号"], "gameModeName": ["游戏模式名称"]})
        multiChampSelect_player_df = pandas.concat([champSelect_metaDf, multiChampSelect_player_df], axis = 1)
    return multiChampSelect_player_df

async def sort_inGame_players(connection: Connection, LoLChampions: dict[int, dict[str, Any]], championSkins: dict[int, dict[str, Any]], summonerIcons: dict[int, dict[str, Any]], spells: dict[int, dict[str, Any]], skipBot: bool = False, infos: Optional[dict[str, dict[str, Any]]] = None, log: Optional[LogManager] = None, verbose: bool = True) -> pandas.DataFrame:
    '''
    将游戏内的玩家信息整理成一个表格。<br>Organize the in-game players into a dataframe.
    
    :param connection: 通过lcu-driver库创建的用于访问LCU API的连接对象。<br>A Connection object created through lcu-driver library, meant to access LCU API.
    :type connection: Connection
    :param LoLChampions: 整理后的英雄数据资源。键是英雄序号，值是英雄信息字典。<br>Organized champion data resource. Each key is a championId, and each value is a champion information dictionary.
    
        原始英雄数据资源可通过以下链接获取：<br>The raw champion data resource can be obtained through the following links:
        - https://raw.communitydragon.org/pbe/plugins/rcp-be-lol-game-data/global/default/v1/champion-summary.json
        - https://raw.communitydragon.org/pbe/plugins/rcp-be-lol-game-data/global/default/v1/champions/{championId}.json
        
        也可以通过以下LCU接口获取：<br>It can also be obtained from the following LCU endpoints:
        - `GET /lol-game-data/assets/v1/champion-summary.json`
        - `GET /lol-game-data/assets/v1/champions/{championId}.json`
        - `GET /lol-champions/v1/inventories/{summonerId}/champions`
    :type LoLChampions: dict[int, dict[str, Any]]
    :param championSkins: 整理后的英雄皮肤数据资源。键是皮肤序号，值是皮肤信息字典。<br>Organized champion skin data resource. Each key is a skinId, and each value is a skin information dictionary.
    
        原始英雄皮肤数据资源可通过以下链接获取：<br>The raw champion skin data resource can be obtained through the following link:
        - https://raw.communitydragon.org/pbe/plugins/rcp-be-lol-game-data/global/default/v1/skins.json
        
        也可以通过以下LCU接口获取：<br>It can also be obtained from the following LCU endpoints:
        - `GET /lol-game-data/assets/v1/skins.json`
        - `GET /lol-champions/v1/inventories/{summonerId}/champions`
    :type championSkins: dict[int, dict[str, Any]]
    :param summonerIcons: 整理后的召唤师图标数据资源。键是召唤师图标序号，值是召唤师图标信息字典。<br>Organized champion skin data resource. Each key is a profileIconId, and each value is a summoner icon information dictionary.
    
        原始召唤师图标数据资源可通过以下链接获取：<br>The raw summoner icon data resource can be obtained through the following link:
        - https://raw.communitydragon.org/pbe/plugins/rcp-be-lol-game-data/global/default/v1/summoner-icons.json
        
        也可以通过以下LCU接口获取：<br>It can also be obtained from the following LCU endpoint:
        - `GET /lol-game-data/assets/v1/summoner-icons.json`
    :type summonerIcons: dict[int, dict[str, Any]]
    :param spells: 整理后的召唤师技能数据资源。键是召唤师技能序号，值是召唤师技能信息字典。<br>Organized summoner spell data resource. Each key is a spellId, and each value is a summoner spell information dictionary.
    
        原始召唤师技能数据资源可通过以下链接获取：<br>The raw summoner spell data resource can be obtained through the following link:
        - https://raw.communitydragon.org/pbe/plugins/rcp-be-lol-game-data/global/default/v1/summoner-spells.json
        
        也可以通过以下LCU接口获取：<br>It can also be obtained from the following LCU endpoint:
        - `GET /lol-game-data/assets/v1/summoner-spells.json`
    :type spells: dict[int, dict[str, Any]]
    :param skipBot: 是否跳过电脑玩家的整理。默认为是。<br>Whether to skip organizing bot champion data. True by default.
    :type skipBot: bool
    :param infos: 召唤师信息缓存字典。键是玩家通用唯一识别码，值是召唤师信息字典。<br>Summoner information cache dictionary. Each key is a puuid, and each value is a summoner information dictionary.
    :type infos: dict[str, dict[str, Any]]
    :param log: 日志管理对象。如果未指定，则使用传统的输入和打印函数。<br>A LogManager object. If unspecified, traditional `input` and `print` functions will be used instead.
    :type log: LogManager
    :param verbose: 日志管理对象的`logPrint`方法的参数之一，表示是否开启终端输出。如果值为真，则在终端输出提示，否则只输出到日志中。默认为真。<br>One of parameters of `logPrint` method of a LogManager object, which means whether to enable terminal output. If the value is True, hints will be printed into terminal, otherwise they'll only be output to log. True by default.
    :type verbose: bool
    :return: 游戏内玩家数据框。<br>In-game player dataframe.
    :rtype: pandas.DataFrame
    '''
    if infos == None:
        infos = {}
    if log == None:
        log = LogManager()
    logPrint = log.logPrint
    inGame_player_header_keys: list[str] = list(inGame_player_header.keys())
    inGame_player_data: dict[str, list[Any]] = {key: [] for key in inGame_player_header_keys}
    gameflow_phase: str = await (await connection.request("GET", "/lol-gameflow/v1/gameflow-phase")).json()
    if gameflow_phase in {"InProgress", "Reconnect"}:
        gameflow_session: dict[str, Any] = await (await connection.request("GET", "/lol-gameflow/v1/session")).json()
        playerChampionSelections: dict[str, dict[str, Any]] = {player["puuid"]: player for player in gameflow_session["gameData"]["playerChampionSelections"]}
        teamOne: list[dict[str, Any]] = gameflow_session["gameData"]["teamOne"]
        teamTwo: list[dict[str, Any]] = gameflow_session["gameData"]["teamTwo"]
        for player in teamOne + teamTwo:
            player_info: dict[str, Any] = {}
            loadout: dict[str, Any] = {}
            if "puuid" in player and bool(player["puuid"]): #主播模式的玩家的玩家通用唯一识别码是null（The puuid of the player who enables Streamer Mode is null）
                player_info_recapture: int = 0
                player_info = await get_info(connection, player["puuid"], infos = infos)
                while not player_info["info_got"] and player_info["body"]["httpStatus"] != 404 and player_info_recapture < 3:
                    logPrint(player_info["message"], verbose = verbose)
                    player_info_recapture += 1
                    logPrint("参与者序号为%d的玩家信息（玩家通用唯一识别码：%s）获取失败！正在第%d次尝试重新获取该玩家信息……\nInformation of player (puuid: %s, teamParticipantId: %d) capture failed! Recapturing this player's information ... Times tried: %d" %(player["teamParticipantId"], player["puuid"], player_info_recapture, player["puuid"], player["teamParticipantId"], player_info_recapture), verbose = verbose)
                    player_info = await get_info(connection, player["puuid"])
                if not player_info["info_got"]:
                    logPrint(player_info["message"], verbose = verbose)
                    logPrint("参与者序号为%d的玩家信息（玩家通用唯一识别码：%s）获取失败！\nInformation of player (puuid: %s, teamParticipantId: %d) capture failed!" %(player["teamParticipantId"], player["puuid"], player["puuid"], player["teamParticipantId"]), verbose = verbose)
                loadout_got: bool = player["puuid"] in playerChampionSelections
                if loadout_got:
                    loadout = playerChampionSelections[player["puuid"]]
            else:
                loadout_got = False
                if skipBot:
                    continue
            for i in range(len(inGame_player_header_keys)):
                key: str = inGame_player_header_keys[i]
                if i <= 29:
                    if i == 4: #选用分路（`selectedPosition`）
                        to_append = positions[player["selectedPosition"]]
                    elif i == 11 or i == 12: #阵营代号和阵营（`teamId` and `team_color`）
                        teamId: int = 100 if player in teamOne else 200 if player in teamTwo else 0
                        to_append: Any = teamId if i == 11 else team_colors_int[teamId]
                    elif i == 13 or i == 14: #英雄相关键（Champion-related keys）
                        to_append = LoLChampions[player["championId"]][key.split()[1]] if player["championId"] in LoLChampions else ""
                    elif i >= 15 and i <= 24: #上次选用皮肤相关键（Last selected skin-related keys）
                        lastSelectedSkinIndex: int = 0 if player["lastSelectedSkinIndex"] == 0 else player["championId"] * 1000 + player["lastSelectedSkinIndex"] #仅考虑非经典皮肤。下同（Only considering non-classic skins. So does the following）
                        if lastSelectedSkinIndex != 0 and lastSelectedSkinIndex in championSkins and key.split()[1] in championSkins[lastSelectedSkinIndex]:
                            if i == 22: #上次选用皮肤品质（`lastSelectedSkin rarity`）
                                to_append = krarities[championSkins[lastSelectedSkinIndex][key.split()[1]]]
                            else:
                                to_append = championSkins[lastSelectedSkinIndex][key.split()[1]]
                        else:
                            to_append = ""
                    elif i == 25 or i == 26: #召唤师图标相关键（Profile icon-related keys）
                        to_append = summonerIcons[player["profileIconId"]].get(key.split()[1], "") if player["profileIconId"] in summonerIcons else ""
                    elif i == 27 or i == 28: #召唤师信息相关键（Summoner information-related keys）
                        to_append = player_info["body"][key] if "puuid" in player and player_info["info_got"] else ""
                    elif i == 29: #电脑玩家（`isHumanoid`）
                        to_append = not "puuid" in player or player["puuid"] == BOT_UUID
                    else:
                        to_append = player.get(key, "") #人类玩家和电脑玩家的数据格式不同（The formats of human and bot players' data aren't the same）
                else:
                    if loadout_got:
                        if i >= 33 and i <= 42: #选用皮肤相关键（Selected skin-related keys）
                            selectedSkinIndex: int = 0 if loadout["selectedSkinIndex"] == 0 else player["championId"] * 1000 + loadout["selectedSkinIndex"]
                            if selectedSkinIndex != 0 and selectedSkinIndex in championSkins and key.split()[1] in championSkins[selectedSkinIndex]:
                                if i == 40: #上次选用皮肤品质（`selectedSkin rarity`）
                                    to_append = krarities[championSkins[selectedSkinIndex][key.split()[1]]]
                                else:
                                    to_append = championSkins[selectedSkinIndex][key.split()[1]]
                            else:
                                to_append = ""
                        elif i >= 43: #召唤师技能相关键（Summoner spell-related keys）
                            spellId: int = loadout["%sId" %(key.split()[0])]
                            to_append = spells[spellId][key.split()[1]] if spellId in spells else ""
                        else:
                            to_append = loadout[key]
                    else:
                        to_append = ""
                inGame_player_data[key].append(to_append)
    inGame_player_statistics_output_order: list[int] = [11, 12, 27, 28, 7, 3, 25, 9, 10, 29, 13, 14, 43, 45, 4, 5, 16, 34]
    inGame_player_data_organized: dict[str, list[Any]] = {inGame_player_header_keys[i]: inGame_player_data[inGame_player_header_keys[i]] for i in inGame_player_statistics_output_order}
    inGame_player_df: pandas.DataFrame = pandas.DataFrame(data = inGame_player_data_organized)
    optimize_bool_display(inGame_player_df)
    inGame_player_df = pandas.concat([pandas.DataFrame([inGame_player_header])[inGame_player_df.columns], inGame_player_df], ignore_index = True)
    return inGame_player_df

async def sort_eog_playerstat_lol_data(connection: Connection, summonerIcons: dict[int, dict[str, Any]], spells: dict[int, dict[str, Any]], LoLItems: dict[int, dict[str, Any]], perks: dict[int, dict[str, Any]], perkstyles: dict[int, dict[str, Any]], CherryAugments: dict[int, dict[str, Any]], skipBot: bool = False) -> pandas.DataFrame:
    '''
    将一场英雄联盟对局的赛后结算阶段中的玩家信息整理成表格。<br>Organize player information during the end-of-game stage of a LoL match into a dataframe.
    
    :param connection: 通过lcu-driver库创建的用于访问LCU API的连接对象。<br>A Connection object created through lcu-driver library, meant to access LCU API.
    :type connection: Connection
    :param summonerIcons: 整理后的召唤师图标数据资源。键是召唤师图标序号，值是召唤师图标信息字典。<br>Organized champion skin data resource. Each key is a profileIconId, and each value is a summoner icon information dictionary.
    
        原始召唤师图标数据资源可通过以下链接获取：<br>The raw summoner icon data resource can be obtained through the following link:
        - https://raw.communitydragon.org/pbe/plugins/rcp-be-lol-game-data/global/default/v1/summoner-icons.json
        
        也可以通过以下LCU接口获取：<br>It can also be obtained from the following LCU endpoint:
        - `GET /lol-game-data/assets/v1/summoner-icons.json`
    :type summonerIcons: dict[int, dict[str, Any]]
    :param spells: 整理后的召唤师技能数据资源。键是召唤师技能序号，值是召唤师技能信息字典。<br>Organized summoner spell data resource. Each key is a spellId, and each value is a summoner spell information dictionary.
    
        原始召唤师技能数据资源可通过以下链接获取：<br>The raw summoner spell data resource can be obtained through the following link:
        - https://raw.communitydragon.org/pbe/plugins/rcp-be-lol-game-data/global/default/v1/summoner-spells.json
        
        也可以通过以下LCU接口获取：<br>It can also be obtained from the following LCU endpoint:
        - `GET /lol-game-data/assets/v1/summoner-spells.json`
    :type spells: dict[int, dict[str, Any]]
    :param LoLItems: 整理后的英雄联盟装备信息。键是装备序号，值是装备信息字典。<br>Organized LoL item data resource. Each key is an itemId, and each value is an item information dictionary.
    
        原始英雄联盟装备数据资源可通过以下链接获取：<br>The raw LoL item data resource can be obtained through the following link:
        - https://raw.communitydragon.org/pbe/plugins/rcp-be-lol-game-data/global/default/v1/items.json
        
        也可以通过以下LCU接口获取：<br>It can also be obtained from the following LCU endpoint:
        - `GET /lol-game-data/assets/v1/items.json` LoLItems: dict[int, dict[str, Any]]
    :param perks: 整理后的符文信息。键是符文序号，值是符文信息字典。<br>Organized perk data resource. Each key is a perkId, and each value is a perk information dictionary.
    
        原始符文数据资源可通过以下链接获取：<br>The raw perk data resource can be obtained through the following link:
        - https://raw.communitydragon.org/pbe/plugins/rcp-be-lol-game-data/global/default/v1/perks.json
        
        也可以通过以下LCU接口获取：<br>It can also be obtained from the following LCU endpoint:
        - `GET /lol-game-data/assets/v1/perks.json`
    :type perks: dict[int, dict[str, Any]]
    :param perkstyles: 整理后的符文系信息。键是符文系序号，值是符文系信息字典。<br>Organized perkstyle data resource. Each key is a perkstyleId, and each value is a perkstyle information dictionary.
    
        原始符文系数据资源可通过以下链接获取：<br>The raw perkstyle data resource can be obtained through the following link:
        - https://raw.communitydragon.org/pbe/plugins/rcp-be-lol-game-data/global/default/v1/perkstyles.json
        
        也可以通过以下LCU接口获取：<br>It can also be obtained from the following LCU endpoint:
        - `GET /lol-game-data/assets/v1/perkstyles.json`
    :type perkstyles: dict[int, dict[str, Any]]
    :param CherryAugments: 整理后的斗魂竞技场强化符文信息。键是强化符文序号，值是强化符文信息字典。<br>Organized Arena augment data resource. Each key is an augmentId, and each value is an augment information dictionary.
    
        原始斗魂竞技场强化符文数据资源可通过以下链接获取：<br>The raw Arena augment data resource can be obtained through the following link:
        - https://raw.communitydragon.org/pbe/plugins/rcp-be-lol-game-data/global/default/v1/cherry-augments.json
        
        也可以通过以下LCU接口获取：<br>It can also be obtained from the following LCU endpoint:
        - `GET /lol-game-data/assets/v1/cherry-augments.json`
    :type CherryAugments: dict[int, dict[str, Any]]
    :param skipBot: 是否跳过电脑玩家的整理。默认为是。<br>Whether to skip organizing bot champion data. True by default.
    :type skipBot: bool
    :return: 赛后结算阶段的玩家信息表。<br>End-of-game player dataframe.
    :rtype: pandas.DataFrame
    '''
    eog_playerstat_data_lol_header_keys: list[str] = list(eog_playerstat_data_lol_header.keys())
    eog_playerstat_data_lol: dict[str, list[Any]] = {key: [] for key in eog_playerstat_data_lol_header_keys}
    eog_stats_block: dict[str, Any] = await (await connection.request("GET", "/lol-end-of-game/v1/eog-stats-block")).json()
    if not (isinstance(eog_stats_block, dict) and "errorCode" in eog_stats_block):
        for team in eog_stats_block["teams"]:
            for player in team["players"]:
                if player["botPlayer"] and skipBot:
                    continue
                stats: dict[str, Any] = player["stats"]
                for i in range(len(eog_playerstat_data_lol_header_keys)):
                    key: str = eog_playerstat_data_lol_header_keys[i]
                    if i <= 47:
                        if i == 4: #推测角色定位（`detectedTeamPosition`）
                            to_append: Any = positions[player["detectedTeamPosition"]]
                        elif i == 6: #本人标记（`isLocalPlayer`）
                            to_append = "☆" if player["isLocalPlayer"] else ""
                        elif i == 17: #选择角色定位（`selectedPosition`）
                            to_append = positions[player["selectedPosition"]]
                        elif i >= 27 and i <= 40: #装备相关键（Item-related keys）
                            itemId: int = player["items"][int(key.split("_")[0][4:])]
                            to_append = "" if itemId == 0 else LoLItems[itemId][key.split("_")[1]] if itemId in LoLItems else itemId if i <= 33 else ""
                        elif i == 41 or i == 42: #召唤师图标相关键（Summoner icon-related keys）
                            profileIconId: int = player["profileIconId"]
                            to_append = summonerIcons[profileIconId][key.split("_")[1]] if profileIconId in summonerIcons and key.split("_")[1] in summonerIcons[profileIconId] else profileIconId if i == 41 else ""
                        elif i >= 43 and i <= 46: #召唤师技能相关键（Summoner spell-related keys）
                            spellId: int = player[key.split("_")[0] + "Id"]
                            to_append = spells[spellId][key.split("_")[1]] if spellId in spells else spellId if i <= 44 else ""
                        elif i == 47: #阵营（`team_color`）
                            to_append = team_colors_int[player["teamId"]]
                        else:
                            to_append = player[key]
                    else:
                        if i in {50, 52, 53, 59, 123, 147, 148, 149, 150, 151}:
                            to_append = bool(stats.get(key.split()[1], 0))
                        elif i == 152: #击杀得分（`stats KDA`）
                            to_append = "%d/%d/%d" %(stats["CHAMPIONS_KILLED"], stats["NUM_DEATHS"], stats["ASSISTS"]) if all(map(lambda x: x in stats, ["CHAMPIONS_KILLED", "NUM_DEATHS", "ASSISTS"])) else ""
                        elif i >= 153 and i <= 156: #符文系相关键（Perkstyle-related keys）
                            if key.split()[1] in stats:
                                perkstyleId: int = stats[key.split()[1]]
                                to_append = perkstyles[perkstyleId][key.split()[2]] if perkstyleId in perkstyles else perkstyleId if i == 153 or i == 155 else ""
                            else:
                                to_append = ""
                        elif i >= 157 and i <= 174: #符文相关键（Perk-related keys）
                            if key.split()[1] in stats:
                                perkId = stats[key.split()[1]]
                                if perkId in perks:
                                    if i <= 162:
                                        perk_EndOfGameStatDescs: str = "".join(list(map(lambda x: x + "。", perks[perkId]["endOfGameStatDescs"])))
                                        perk_EndOfGameStatDescs = perk_EndOfGameStatDescs.replace("@eogvar1@", str(stats[key.split()[1] + "_VAR1"]))
                                        perk_EndOfGameStatDescs = perk_EndOfGameStatDescs.replace("@eogvar2@", str(stats[key.split()[1] + "_VAR2"]))
                                        perk_EndOfGameStatDescs = perk_EndOfGameStatDescs.replace("@eogvar3@", str(stats[key.split()[1] + "_VAR3"]))
                                        to_append = perk_EndOfGameStatDescs
                                    else:
                                        to_append = perks[perkId][key.split()[2]]
                                else:
                                    to_append = perkId if i >= 163 and i <= 168 else ""
                            else:
                                to_append = ""
                        elif i >= 175 and i <= 192: #强化符文相关键（Augment-related keys）
                            if key.split()[1] in stats:
                                playerAugmentId: int = stats[key.split()[1]]
                                if playerAugmentId == 0:
                                    to_append = ""
                                elif playerAugmentId in CherryAugments:
                                    if i <= 180: #强化符文名称（`nameTRA`）
                                        to_append = CherryAugments[playerAugmentId]["nameTRA"]
                                    elif i <= 186: #强化符文图标路径（`augmentIconPath`）
                                        to_append = CherryAugments[playerAugmentId]["augmentSmallIconPath"].replace("_small.png", "_large.png")
                                    else: #强化符文等级（`rarity`）
                                        to_append = augment_rarity[CherryAugments[playerAugmentId]["rarity"]]
                                else:
                                    to_append = playerAugmentId if i >= 175 and i <= 180 else ""
                            else:
                                to_append = ""
                        elif i == 193: #子阵营（`playerSubteamColor`）
                            to_append = subteam_colors[stats["PLAYER_SUBTEAM"]] if "PLAYER_SUBTEAM" in stats else ""
                        elif i == 194 or i == 195: #角色绑定装备相关键（`ROLE_BOUND_ITEM`-related keys）
                            roleBoundItemId: int = stats.get("ROLE_BOUND_ITEM", 0)
                            to_append = "" if roleBoundItemId == 0 else LoLItems[roleBoundItemId][key.split(" ")[2]] if roleBoundItemId in LoLItems else roleBoundItemId if i == 194 else ""
                        else:
                            to_append = stats.get(key.split()[1], "")
                    eog_playerstat_data_lol[key].append(to_append)
    eog_playerstat_data_lol_statistics_output_order: list[int] = [25, 47, 117, 193, 6, 24, 14, 15, 23, 13, 12, 41, 42, 10, 0, 8, 9, 17, 26, 11, 1, 2, 3, 19, 18, 20, 16, 4, 58, 21, 43, 45, 22, 44, 46, 7, 27, 28, 29, 30, 31, 32, 33, 34, 35, 36, 37, 38, 39, 40, 119, 194, 195, 152, 101, 175, 187, 181, 102, 176, 188, 182, 103, 177, 189, 183, 104, 178, 190, 184, 105, 179, 191, 185, 106, 180, 192, 186, 51, 71, 48, 56, 57, 136, 125, 128, 99, 61, 139, 126, 98, 60, 138, 55, 127, 129, 130, 134, 135, 132, 133, 100, 62, 140, 131, 143, 146, 145, 120, 144, 54, 63, 64, 66, 65, 141, 49, 124, 67, 68, 69, 70, 137, 72, 153, 154, 73, 155, 156, 74, 75, 76, 77, 163, 169, 157, 78, 79, 80, 81, 164, 170, 158, 82, 83, 84, 85, 165, 171, 159, 86, 87, 88, 89, 166, 172, 160, 90, 91, 92, 93, 167, 173, 161, 94, 95, 96, 97, 168, 174, 162, 121, 122, 147, 50, 123, 52, 53, 150, 149, 148, 151, 59, 118, 142, 107, 108, 109, 110, 111, 112, 113, 114, 115, 116]
    eog_playerstat_data_lol_organized: dict[str, list[Any]] = {eog_playerstat_data_lol_header_keys[i]: eog_playerstat_data_lol[eog_playerstat_data_lol_header_keys[i]] for i in eog_playerstat_data_lol_statistics_output_order}
    eog_playerstat_df_lol: pandas.DataFrame = pandas.DataFrame(data = eog_playerstat_data_lol_organized)
    optimize_bool_display(eog_playerstat_df_lol)
    eog_playerstat_df_lol = pandas.concat([pandas.DataFrame([eog_playerstat_data_lol_header])[eog_playerstat_df_lol.columns], eog_playerstat_df_lol], ignore_index = True)
    return eog_playerstat_df_lol

async def sort_eog_stat_tft_data(connection: Connection, summonerIcons: dict[int, dict[str, Any]]) -> pandas.DataFrame: #云顶之弈的电脑玩家无法与人类玩家进行区分（Bot players in TFT can't be distinguished from human players）
    '''
    将一场云顶之弈对局的赛后结算阶段中的玩家信息整理成表格。<br>Organize player information during the end-of-game stage of a TFT match into a dataframe.
    
    :param connection: 通过lcu-driver库创建的用于访问LCU API的连接对象。<br>A Connection object created through lcu-driver library, meant to access LCU API.
    :type connection: Connection
    :param summonerIcons: 整理后的召唤师图标数据资源。键是召唤师图标序号，值是召唤师图标信息字典。<br>Organized champion skin data resource. Each key is a profileIconId, and each value is a summoner icon information dictionary.
    
        原始召唤师图标数据资源可通过以下链接获取：<br>The raw summoner icon data resource can be obtained through the following link:
        - https://raw.communitydragon.org/pbe/plugins/rcp-be-lol-game-data/global/default/v1/summoner-icons.json
        
        也可以通过以下LCU接口获取：<br>It can also be obtained from the following LCU endpoint:
        - `GET /lol-game-data/assets/v1/summoner-icons.json`
    :type summonerIcons: dict[int, dict[str, Any]]
    :return: 赛后结算阶段的玩家信息表。<br>End-of-game player dataframe.
    :rtype: pandas.DataFrame
    '''
    eog_stat_data_tft_header_keys: list[str] = list(eog_stat_data_tft_header.keys())
    eog_stat_data_tft: dict[str, Any] = {key: [] for key in eog_stat_data_tft_header_keys}
    tft_eog_stats: dict[str, Any] = await (await connection.request("GET", "/lol-end-of-game/v1/tft-eog-stats")).json()
    if not (isinstance(tft_eog_stats, dict) and "errorCode" in tft_eog_stats):
        for player in tft_eog_stats["players"]:
            for i in range(len(eog_stat_data_tft_header_keys)):
                key: str = eog_stat_data_tft_header_keys[i]
                if i <= 16:
                    if i == 6: #本人标记（`isLocalPlayer`）
                        to_append: Any = "☆" if player["isLocalPlayer"] else ""
                    elif i >= 15: #召唤师图标相关键（Summoner icon-related keys）
                        to_append = summonerIcons[player["iconId"]][key.split()[1]] if player["iconId"] in summonerIcons and key.split()[1] in summonerIcons[player["iconId"]] else player["iconId"] if i == 15 else ""
                    else:
                        to_append = player[key]
                elif i <= 28: #强化符文相关键（Augment-related keys）
                    if "augments" in player:
                        augment_index: int = int(key.split()[0][7:]) - 1
                        to_append = player["augments"][augment_index][key.split()[1]] if augment_index < len(player["augments"]) else ""
                    else:
                        to_append = ""
                elif i <= 94: #棋子相关键（TFT champion-related keys）
                    unit_index: int = int(key.split()[0][4:])
                    to_append = player["boardPieces"][unit_index][key.split()[1]] if unit_index < len(player["boardPieces"]) else ""
                elif i <= 226: #装备相关键（Item-related keys）
                    unit_index = int(key.split()[0][4:])
                    item_index: int = int(key.split()[1][4:]) - 1
                    to_append = player["boardPieces"][unit_index]["items"][item_index][key.split()[2]] if unit_index < len(player["boardPieces"]) and item_index < len(player["boardPieces"][unit_index]["items"]) else ""
                else:
                    value = player
                    for subkey in key.split():
                        if value == None or not subkey in value:
                            value = ""
                            break
                        else:
                            value = value[subkey]
                    to_append = value
                eog_stat_data_tft[key].append(to_append)
    eog_stat_data_tft_statistics_output_order: list[int] = [6, 14, 10, 11, 13, 8, 4, 15, 16, 12, 5, 7, 229, 227, 228, 3, 2, 9, 235, 236, 234, 230, 231, 232, 233, 0, 20, 26, 23, 17, 21, 27, 24, 18, 22, 28, 25, 19, 1, 29, 32, 33, 31, 30, 34, 96, 98, 97, 95, 100, 102, 101, 99, 104, 106, 105, 103, 35, 38, 39, 37, 36, 40, 108, 110, 109, 107, 112, 114, 113, 111, 116, 118, 117, 115, 41, 44, 45, 43, 42, 46, 120, 122, 121, 119, 124, 126, 125, 123, 128, 130, 129, 127, 47, 50, 51, 49, 48, 52, 132, 134, 133, 131, 136, 138, 137, 135, 140, 142, 141, 139, 53, 56, 57, 55, 54, 58, 144, 146, 145, 143, 148, 150, 149, 147, 152, 154, 153, 151, 59, 62, 63, 61, 60, 64, 156, 158, 157, 155, 160, 162, 161, 159, 164, 166, 165, 163, 65, 68, 69, 67, 66, 70, 168, 170, 169, 167, 172, 174, 173, 171, 176, 178, 177, 175, 71, 74, 75, 73, 72, 76, 180, 182, 181, 179, 184, 186, 185, 183, 188, 190, 189, 187, 77, 80, 81, 79, 78, 82, 192, 194, 193, 191, 196, 198, 197, 195, 200, 202, 201, 199, 83, 86, 87, 85, 84, 88, 204, 206, 205, 203, 208, 210, 209, 207, 212, 214, 213, 211, 89, 92, 93, 91, 90, 94, 216, 218, 217, 215, 220, 222, 221, 219, 224, 226, 225, 223]
    eog_stat_data_tft_organized: dict[str, list[Any]] = {eog_stat_data_tft_header_keys[i]: eog_stat_data_tft[eog_stat_data_tft_header_keys[i]] for i in eog_stat_data_tft_statistics_output_order}
    eog_stat_df_tft: pandas.DataFrame = pandas.DataFrame(data = eog_stat_data_tft_organized)
    optimize_bool_display(eog_stat_df_tft)
    eog_stat_df_tft = pandas.concat([pandas.DataFrame([eog_stat_data_tft_header])[eog_stat_df_tft.columns], eog_stat_df_tft], ignore_index = True)
    return eog_stat_df_tft

async def sort_postgame_players_lol(connection: Connection, sgpSession: SGPSession, matchId: int, queues: dict[int, dict[str, Any]], summonerIcons: dict[int, dict[str, Any]], LoLChampions: dict[int, dict[str, Any]], spells: dict[int, dict[str, Any]], LoLItems: dict[int, dict[str, Any]], perks: dict[int, dict[str, Any]], perkstyles: dict[int, dict[str, Any]], CherryAugments: dict[int, dict[str, Any]], puuid: str | list[str] = "", use_sgp: bool = False, useAllVersions: bool = False, versionList: Optional[list[Patch]] = None, locale: str = "en_US", current_versions: Optional[dict[str, str]] = None, unmapped_keys: Optional[dict[str, set[int]]] = None, log: Optional[LogManager] = None, verbose: bool = True) -> tuple[int, dict[str, Any], pandas.DataFrame]:
    '''
    将一场过往英雄联盟对局中的玩家战绩整理成表格。<br>Organize player stats in a previous LoL match into a dataframe.
    
    :param connection: 通过lcu-driver库创建的用于访问LCU API的连接对象。<br>A Connection object created through lcu-driver library, meant to access LCU API.
    :type connection: Connection
    :param sgpSession: SGP会话对象。<br>An SGPSession object.
    :type sgpSession: SGPSession
    :param matchId: 对局序号。<br>GameId.
    :type matchId: int
    :param queues: 整理后的队列数据资源。键是队列序号，值是游戏模式信息字典。<br>Organized queue data resource. Each key is a queueId, and each value is a game mode information dictionary.
    
        原始队列数据资源可通过以下链接获取：<br>The raw queue data resource can be obtained through the following link:
        - https://raw.communitydragon.org/pbe/plugins/rcp-be-lol-game-data/global/default/v1/queues.json
        
        也可以通过以下LCU接口获取：<br>It can also be obtained from the following LCU endpoint:
        - `GET /lol-game-data/assets/v1/queues.json`
    :type queues: dict[int, dict[str, Any]]
    :param summonerIcons: 整理后的召唤师图标数据资源。键是召唤师图标序号，值是召唤师图标信息字典。<br>Organized champion skin data resource. Each key is a profileIconId, and each value is a summoner icon information dictionary.
    
        原始召唤师图标数据资源可通过以下链接获取：<br>The raw summoner icon data resource can be obtained through the following link:
        - https://raw.communitydragon.org/pbe/plugins/rcp-be-lol-game-data/global/default/v1/summoner-icons.json
        
        也可以通过以下LCU接口获取：<br>It can also be obtained from the following LCU endpoint:
        - `GET /lol-game-data/assets/v1/summoner-icons.json`
    :type summonerIcons: dict[int, dict[str, Any]]
    :param LoLChampions: 整理后的英雄数据资源。键是英雄序号，值是英雄信息字典。<br>Organized champion data resource. Each key is a championId, and each value is a champion information dictionary.
    
        原始英雄数据资源可通过以下链接获取：<br>The raw champion data resource can be obtained through the following links:
        - https://raw.communitydragon.org/pbe/plugins/rcp-be-lol-game-data/global/default/v1/champion-summary.json
        - https://raw.communitydragon.org/pbe/plugins/rcp-be-lol-game-data/global/default/v1/champions/{championId}.json
        
        也可以通过以下LCU接口获取：<br>It can also be obtained from the following LCU endpoints:
        - `GET /lol-game-data/assets/v1/champion-summary.json`
        - `GET /lol-game-data/assets/v1/champions/{championId}.json`
        - `GET /lol-champions/v1/inventories/{summonerId}/champions`
    :type LoLChampions: dict[int, dict[str, Any]]
    :param spells: 整理后的召唤师技能数据资源。键是召唤师技能序号，值是召唤师技能信息字典。<br>Organized summoner spell data resource. Each key is a spellId, and each value is a summoner spell information dictionary.
    
        原始召唤师技能数据资源可通过以下链接获取：<br>The raw summoner spell data resource can be obtained through the following link:
        - https://raw.communitydragon.org/pbe/plugins/rcp-be-lol-game-data/global/default/v1/summoner-spells.json
        
        也可以通过以下LCU接口获取：<br>It can also be obtained from the following LCU endpoint:
        - `GET /lol-game-data/assets/v1/summoner-spells.json`
    :type spells: dict[int, dict[str, Any]]
    :param LoLItems: 整理后的英雄联盟装备信息。键是装备序号，值是装备信息字典。<br>Organized LoL item data resource. Each key is an itemId, and each value is an item information dictionary.
    
        原始英雄联盟装备数据资源可通过以下链接获取：<br>The raw LoL item data resource can be obtained through the following link:
        - https://raw.communitydragon.org/pbe/plugins/rcp-be-lol-game-data/global/default/v1/items.json
        
        也可以通过以下LCU接口获取：<br>It can also be obtained from the following LCU endpoint:
        - `GET /lol-game-data/assets/v1/items.json` LoLItems: dict[int, dict[str, Any]]
    :param perks: 整理后的符文信息。键是符文序号，值是符文信息字典。<br>Organized perk data resource. Each key is a perkId, and each value is a perk information dictionary.
    
        原始符文数据资源可通过以下链接获取：<br>The raw perk data resource can be obtained through the following link:
        - https://raw.communitydragon.org/pbe/plugins/rcp-be-lol-game-data/global/default/v1/perks.json
        
        也可以通过以下LCU接口获取：<br>It can also be obtained from the following LCU endpoint:
        - `GET /lol-game-data/assets/v1/perks.json`
    :type perks: dict[int, dict[str, Any]]
    :param perkstyles: 整理后的符文系信息。键是符文系序号，值是符文系信息字典。<br>Organized perkstyle data resource. Each key is a perkstyleId, and each value is a perkstyle information dictionary.
    
        原始符文系数据资源可通过以下链接获取：<br>The raw perkstyle data resource can be obtained through the following link:
        - https://raw.communitydragon.org/pbe/plugins/rcp-be-lol-game-data/global/default/v1/perkstyles.json
        
        也可以通过以下LCU接口获取：<br>It can also be obtained from the following LCU endpoint:
        - `GET /lol-game-data/assets/v1/perkstyles.json`
    :type perkstyles: dict[int, dict[str, Any]]
    :param CherryAugments: 整理后的斗魂竞技场强化符文信息。键是强化符文序号，值是强化符文信息字典。<br>Organized Arena augment data resource. Each key is an augmentId, and each value is an augment information dictionary.
    
        原始斗魂竞技场强化符文数据资源可通过以下链接获取：<br>The raw Arena augment data resource can be obtained through the following link:
        - https://raw.communitydragon.org/pbe/plugins/rcp-be-lol-game-data/global/default/v1/cherry-augments.json
        
        也可以通过以下LCU接口获取：<br>It can also be obtained from the following LCU endpoint:
        - `GET /lol-game-data/assets/v1/cherry-augments.json`
    :type CherryAugments: dict[int, dict[str, Any]]
    :param puuid: 玩家通用唯一识别码。可以是单一值，也可以是一个列表。这个参数只用于确定敌友阵营。<br>Puuid. Both a single value and a list are supported. This parameter is only used to determine the enemy and ally teams.
    :type puuid: str | list[str]
    :param use_sgp: 是否使用SGP API访问对局记录服务。默认为假。<br>Whether to use SGP API to access match history service. False by default.
    :type use_sgp: bool
    :param useAllVersions: 是否为数据资源异常处理执行版本回溯。默认为假。<br>Whether to perform version backtracking for data resource exception handling. False by default.
    :type useAllVersions: bool
    :param versionList: 适用于CommunityDragon数据库的版本对象列表。<br>A list of Patch objects compatible with CommunityDragon database versioning.
    :type versionList: list[Patch]
    :param locale: 语言文化代码。默认使用美式英语。<br>Language code. English (US) by default.
    :type locale: str
    :param current_versions: 各数据资源目前正在使用的版本信息。<br>Current patches of data resources.
    :type current_versions: dict[str, str]
    :param unmapped_keys: 各数据资源未找到的键。用于控制数据未找到匹配记录的提示最多输出一次。<br>Unmapped keys in all data resources, used to control the hint about data not found to be printed at most once.
    :type unmapped_keys: dict[str, set[int]]
    :param log: 日志管理对象。如果未指定，则使用传统的输入和打印函数。<br>A LogManager object. If unspecified, traditional `input` and `print` functions will be used instead.
    :type log: LogManager
    :param verbose: 日志管理对象的`logPrint`方法的参数之一，表示是否开启终端输出。如果值为真，则在终端输出提示，否则只输出到日志中。默认为真。<br>One of parameters of `logPrint` method of a LogManager object, which means whether to enable terminal output. If the value is True, hints will be printed into terminal, otherwise they'll only be output to log. True by default.
    :type verbose: bool
    :return: 英雄联盟对局概要数据框。<br>LoL match summary dataframe.
    :rtype: pandas.DataFrame.
    '''
    if versionList == None:
        versionList = []
    if log == None:
        log = LogManager()
    current_party: dict[str, Any] = await (await connection.request("GET", "/lol-lobby/v1/parties/player")).json()
    platformId: str = current_party["platformId"]
    match_id: str = f"{platformId}_{matchId}"
    puuidList: list[str] = [puuid] if isinstance(puuid, str) else puuid
    if use_sgp:
        status, LoLGame_summary = await get_game_summary_sgp(connection, sgpSession, match_id, skipTFT = True)
        if status == 200:
            LoLGame_summary_df: pandas.DataFrame = sort_LoLGame_summary_sgp(LoLGame_summary, queues, summonerIcons, LoLChampions, spells, LoLItems, perks, perkstyles, CherryAugments, gameIndex = 1, current_puuid = puuidList, useAllVersions = useAllVersions, versionList = versionList, locale = locale, current_versions = current_versions, unmapped_keys = unmapped_keys, sortStats = False, log = log, verbose = verbose)[0]
        else:
            LoLGame_summary_header_keys: list[str] = list(LoLGame_summary_sgp_header.keys())
            LoLGame_summary_data: dict[str, list[Any]] = {key: [] for key in LoLGame_summary_header_keys}
            LoLGame_summary_statistics_output_order: list[int] = [228, 219, 112, 646, 148, 131, 132, 146, 128, 147, 68, 21, 185, 54, 643, 644, 96, 133, 125, 82, 152, 135, 52, 51, 55, 224, 225, 187, 188, 189, 190, 191, 192, 193, 222, 118, 201, 213, 119, 202, 214, 120, 203, 215, 121, 204, 216, 122, 205, 217, 123, 206, 218, 95, 64, 45, 231, 232, 235, 236, 98, 94, 99, 49, 72, 71, 74, 73, 66, 167, 129, 113, 174, 153, 164, 157, 115, 102, 169, 156, 114, 101, 168, 97, 61, 60, 58, 59, 161, 162, 166, 158, 159, 116, 103, 170, 62, 176, 179, 178, 136, 177, 65, 79, 233, 80, 234, 93, 57, 163, 105, 155, 160, 171, 172, 83, 84, 106, 108, 173, 85, 107, 67, 47, 109, 110, 100, 48, 56, 78, 130, 127, 111, 43, 44, 104, 69, 70, 175, 63, 46, 81, 154, 165, 137, 139, 141, 142, 229, 144, 145, 620, 634, 626, 622, 627, 623, 628, 624, 629, 625, 638, 636, 639, 637, 616, 614, 615, 180, 50, 149, 150, 75, 76, 77, 183, 182, 181, 237, 117, 143, 690, 676, 661, 746, 692, 689, 693, 665, 678, 733, 710, 705, 739, 719, 730, 723, 707, 696, 735, 722, 706, 695, 734, 691, 673, 672, 670, 671, 727, 728, 732, 724, 725, 708, 697, 736, 674, 741, 744, 743, 712, 742, 677, 683, 684, 688, 669, 729, 699, 721, 726, 747, 737, 738, 686, 687, 700, 701, 679, 663, 702, 703, 694, 664, 668, 682, 711, 709, 704, 659, 660, 698, 680, 681, 740, 675, 662, 685, 720, 731, 713, 714, 715, 716, 745, 717, 718, 820, 768, 767, 791, 777, 762, 848, 849, 851, 793, 790, 794, 766, 779, 835, 811, 806, 841, 821, 832, 825, 808, 797, 837, 824, 807, 796, 836, 792, 774, 773, 771, 772, 829, 830, 834, 826, 827, 809, 798, 838, 775, 843, 846, 845, 813, 844, 778, 784, 785, 852, 789, 770, 831, 800, 828, 823, 850, 839, 840, 787, 788, 780, 764, 803, 804, 801, 802, 795, 765, 769, 783, 812, 810, 805, 760, 761, 799, 781, 782, 842, 776, 763, 786, 822, 833, 814, 815, 816, 817, 847, 818, 819, 239, 240, 241, 242, 243, 244, 245, 246, 247, 248, 249, 250, 251, 252, 253, 254, 255, 256, 257, 258, 259, 260, 261, 262, 263, 264, 265, 266, 267, 268, 269, 270, 271, 382, 272, 273, 274, 275, 276, 277, 278, 279, 280, 281, 282, 283, 383, 284, 285, 286, 384, 287, 288, 289, 290, 291, 292, 293, 294, 295, 296, 297, 298, 299, 300, 301, 302, 303, 304, 305, 306, 307, 308, 309, 310, 311, 312, 313, 314, 315, 316, 317, 318, 319, 320, 385, 321, 322, 323, 324, 325, 326, 327, 328, 329, 330, 331, 386, 332, 333, 334, 335, 336, 337, 338, 339, 340, 341, 342, 343, 344, 345, 346, 347, 348, 349, 350, 351, 352, 353, 354, 355, 356, 357, 358, 359, 360, 361, 362, 363, 364, 365, 366, 367, 368, 369, 370, 371, 372, 373, 374, 375, 376, 377, 378, 379, 380, 381, 387, 388, 389, 390, 391, 392, 393, 394, 395, 396, 397, 398, 399, 400, 401, 402, 403, 404, 405, 406, 407, 408, 409, 410, 411, 412, 413, 414, 415, 416, 417, 418, 419, 420, 421, 422, 423, 424, 425, 426, 427, 428, 429, 430, 431, 432, 433, 434, 435, 436, 437, 438, 439, 440, 441, 442, 443, 444, 445, 446, 447, 448, 449, 450, 451, 452, 453, 454, 455, 456, 457, 458, 459, 460, 461, 462, 463, 464, 465, 466, 467, 468, 469, 470, 471, 472, 473, 474, 475, 476, 477, 478, 479, 480, 481, 482, 483, 484, 485, 486, 487, 488, 489, 490, 491, 492, 493, 494, 495, 496, 497, 498, 499, 500, 501, 502, 503, 504, 505, 506, 507, 508, 509, 510, 511, 512, 513, 514, 515, 516, 517, 518, 519, 520, 521, 522, 523, 524, 525, 526, 527, 528, 529, 530, 531, 532, 533, 534, 535, 536, 537, 538, 539, 540, 541, 542, 543, 544, 545, 546, 547, 548, 549, 550, 551, 552, 553, 554, 555, 556, 557, 558, 559, 560, 561, 562, 563, 564, 565, 566, 567, 568, 569, 570, 571, 572, 573, 574, 575, 576, 577, 578, 579, 580, 581, 582, 583, 584, 238]
            LoLGame_summary_data_organized: dict[str, list[Any]] = {LoLGame_summary_header_keys[i]: LoLGame_summary_data[LoLGame_summary_header_keys[i]] for i in LoLGame_summary_statistics_output_order}
            LoLGame_summary_df = pandas.DataFrame(data = LoLGame_summary_data_organized)
            LoLGame_summary_df = pandas.concat([pandas.DataFrame([LoLGame_summary_sgp_header])[LoLGame_summary_df.columns], LoLGame_summary_df], ignore_index = True)
    else:
        status, LoLGame_summary = await get_LoLGame_summary(connection, matchId, log = log)
        if status == 200:
            LoLGame_summary_df = sort_LoLGame_summary(LoLGame_summary, queues, summonerIcons, LoLChampions, spells, LoLItems, perks, perkstyles, CherryAugments, gameIndex = 1, current_puuid = puuidList, useAllVersions = useAllVersions, versionList = versionList, locale = locale, current_versions = current_versions, unmapped_keys = unmapped_keys, sortStats = False, log = log, verbose = verbose)[0]
        else:
            LoLGame_summary_header_keys: list[str] = list(LoLGame_summary_header.keys())
            LoLGame_summary_data: dict[str, list[Any]] = {key: [] for key in LoLGame_summary_header_keys}
            #数据框列排序（Dataframe column sorting）
            LoLGame_summary_statistics_output_order: list[int] = [42, 214, 16, 231, 26, 20, 27, 25, 24, 22, 19, 31, 35, 36, 226, 227, 229, 230, 46, 38, 39, 160, 161, 162, 163, 164, 165, 166, 215, 116, 196, 208, 117, 197, 209, 118, 198, 210, 119, 199, 211, 120, 200, 212, 121, 201, 213, 74, 51, 43, 218, 219, 222, 223, 47, 144, 145, 76, 73, 77, 55, 54, 59, 58, 57, 56, 52, 148, 133, 86, 153, 138, 146, 140, 114, 80, 150, 139, 113, 79, 149, 75, 49, 48, 142, 147, 141, 115, 81, 151, 50, 154, 157, 156, 135, 155, 63, 220, 64, 221, 143, 82, 84, 83, 152, 65, 78, 192, 194, 180, 174, 181, 175, 182, 176, 183, 177, 184, 178, 185, 179, 44, 53, 137, 45, 60, 61, 62, 158, 224, 136, 243, 237, 232, 290, 233, 277, 245, 242, 246, 238, 280, 269, 255, 285, 271, 278, 273, 257, 249, 282, 272, 256, 248, 281, 244, 235, 234, 275, 279, 274, 258, 250, 283, 236, 286, 289, 288, 270, 287, 239, 240, 276, 251, 253, 252, 291, 284, 241, 247, 293, 304, 298, 292, 351, 352, 354, 294, 338, 306, 303, 307, 299, 341, 330, 316, 346, 332, 339, 334, 318, 310, 343, 333, 317, 309, 342, 305, 296, 295, 336, 340, 335, 319, 311, 344, 297, 347, 350, 349, 331, 348, 300, 301, 355, 337, 312, 313, 314, 353, 345, 302, 308]
            LoLGame_summary_data_organized: dict[str, list[Any]] = {LoLGame_summary_header_keys[i]: LoLGame_summary_data[LoLGame_summary_header_keys[i]] for i in LoLGame_summary_statistics_output_order}
            LoLGame_summary_df = pandas.DataFrame(data = LoLGame_summary_data_organized)
            LoLGame_summary_df = pandas.concat([pandas.DataFrame([LoLGame_summary_header])[LoLGame_summary_df.columns], LoLGame_summary_df], ignore_index = True)
    LoLGame_summary_df = LoLGame_summary_df.transpose()
    return (status, LoLGame_summary, LoLGame_summary_df)

async def sort_postgame_players_tft(connection: Connection, sgpSession: SGPSession, matchId: int, queues: dict[int, dict[str, Any]], TFTAugments: dict[str, dict[str, Any]], TFTChampions: dict[str, dict[str, Any]], TFTItems: dict[str, dict[str, Any]], TFTCompanions: dict[str, dict[str, Any]], TFTTraits: dict[str, dict[str, Any]], puuid: str | list[str] = "", useAllVersions: bool = True, versionList: Optional[list[Patch]] = None, locale: str = "en_US", current_versions: Optional[dict[str, str]] = None, unmapped_keys: Optional[dict[str, set[Any]]] = None, infos: Optional[dict[str, dict[str, Any]]] = None, log: Optional[LogManager] = None, verbose: bool = True) -> tuple[int, dict[str, Any], pandas.DataFrame]:
    '''
    将一场过往云顶之弈对局中的玩家战绩整理成表格。<br>Organize player stats in a previous TFT match into a dataframe.
    
    :param connection: 通过lcu-driver库创建的用于访问LCU API的连接对象。<br>A Connection object created through lcu-driver library, meant to access LCU API.
    :type connection: Connection
    :param sgpSession: SGP会话对象。<br>An SGPSession object.
    :type sgpSession: SGPSession
    :param matchId: 对局序号。<br>GameId.
    :type matchId: int
    :param queues: 整理后的队列数据资源。键是队列序号，值是游戏模式信息字典。<br>Organized queue data resource. Each key is a queueId, and each value is a game mode information dictionary.
    
        原始队列数据资源可通过以下链接获取：<br>The raw queue data resource can be obtained through the following link:
        - https://raw.communitydragon.org/pbe/plugins/rcp-be-lol-game-data/global/default/v1/queues.json
        
        也可以通过以下LCU接口获取：<br>It can also be obtained from the following LCU endpoint:
        - `GET /lol-game-data/assets/v1/queues.json`
    :type queues: dict[int, dict[str, Any]]
    :param TFTAugments: 整理后的云顶之弈强化符文数据资源。键是强化符文代码，值是强化符文信息字典。<br>Organized TFT augment data resource. Each key is an augmentId, and each value is an augment information dictionary.
    
        原始云顶之弈强化符文数据资源可通过以下链接获取：<br>The raw TFT augment data resource can be obtained through the following link:
        - https://raw.communitydragon.org/pbe/cdragon/tft/en_us.json
    :type TFTAugments: dict[str, dict[str, Any]]
    :param TFTChampions: 整理后的云顶之弈英雄数据资源。键是英雄代码，值是英雄信息字典。<br>Organized TFT champion data resource. Each key is a championid, and each value is a champion information dictionary.
    
        原始云顶之弈英雄数据资源可通过以下链接获取：<br>The raw TFT champion data resource can be obtained through the following link:
        - https://raw.communitydragon.org/pbe/plugins/rcp-be-lol-game-data/global/default/v1/tftchampions.json
        
        也可以通过以下LCU接口获取：<br>It can also be obtained from the following LCU endpoint:
        - `GET /lol-game-data/assets/v1/tftchampions.json`
    :type TFTChampions: dict[str, dict[str, Any]]
    :param TFTItems: 整理后的云顶之弈装备信息。键是装备代码，值是装备信息字典。<br>Organized TFT item data resource. Each key is an itemId, and each value is an item information dictionary.
    
        原始云顶之弈装备数据资源可通过以下链接获取：<br>The raw TFT item data resource can be obtained through the following link:
        - https://raw.communitydragon.org/pbe/plugins/rcp-be-lol-game-data/global/default/v1/tftitems.json
        
        也可以通过以下LCU接口获取：<br>It can also be obtained from the following LCU endpoint:
        - `GET /lol-game-data/assets/v1/tftitems.json`
    :type TFTItems: dict[int, dict[str, Any]]
    :param TFTCompanions: 整理后的小小英雄信息。键是小小英雄代码，值是小小英雄信息字典。<br>Organized companion data resource. Each key is a companionId, and each value is a companion information dictionary.
    
        原始小小英雄数据资源可通过以下链接获取：<br>The raw companion data resource can be obtained through the following link:
        - https://raw.communitydragon.org/pbe/plugins/rcp-be-lol-game-data/global/default/v1/companions.json
        
        也可以通过以下LCU接口获取：<br>It can also be obtained from the following LCU endpoint:
        - `GET /lol-game-data/assets/v1/companions.json`
    :type TFTCompanions: dict[str, dict[str, Any]]
    :param TFTTraits: 整理后的云顶之弈羁绊信息。键是羁绊代码，值是羁绊信息字典。<br>Organized TFT trait data resource. Each key is a traitId, and each value is a trait information dictionary.
    
        原始云顶之弈羁绊数据资源可通过以下链接获取：<br>The raw TFT trait data resource can be obtained through the following link:
        - https://raw.communitydragon.org/pbe/plugins/rcp-be-lol-game-data/global/default/v1/tfttraits.json
        
        也可以通过以下LCU接口获取：<br>It can also be obtained from the following LCU endpoint:
        - `GET /lol-game-data/assets/v1/tfttraits.json`
    :type TFTTraits: dict[str, dict[str, Any]]
    :param puuid: 玩家通用唯一识别码。可以是单一值，也可以是一个列表。这个参数只用于确定敌友阵营。<br>Puuid. Both a single value and a list are supported. This parameter is only used to determine the enemy and ally teams.
    :type puuid: str | list[str]
    :param useAllVersions: 是否为数据资源异常处理执行版本回溯。默认为假。<br>Whether to perform version backtracking for data resource exception handling. False by default.
    :type useAllVersions: bool
    :param versionList: 适用于CommunityDragon数据库的版本对象列表。<br>A list of Patch objects compatible with CommunityDragon database versioning.
    :type versionList: list[Patch]
    :param locale: 语言文化代码。默认使用美式英语。<br>Language code. English (US) by default.
    :type locale: str
    :param current_versions: 各数据资源目前正在使用的版本信息。<br>Current patches of data resources.
    :type current_versions: dict[str, str]
    :param unmapped_keys: 各数据资源未找到的键。用于控制数据未找到匹配记录的提示最多输出一次。<br>Unmapped keys in all data resources, used to control the hint about data not found to be printed at most once.
    :type unmapped_keys: dict[str, set[int]]
    :param infos: 召唤师信息缓存字典。键是玩家通用唯一识别码，值是召唤师信息字典。<br>Summoner information cache dictionary. Each key is a puuid, and each value is a summoner information dictionary.
    :type infos: dict[str, dict[str, Any]]
    :param log: 日志管理对象。如果未指定，则使用传统的输入和打印函数。<br>A LogManager object. If unspecified, traditional `input` and `print` functions will be used instead.
    :type log: LogManager
    :param verbose: 日志管理对象的`logPrint`方法的参数之一，表示是否开启终端输出。如果值为真，则在终端输出提示，否则只输出到日志中。默认为真。<br>One of parameters of `logPrint` method of a LogManager object, which means whether to enable terminal output. If the value is True, hints will be printed into terminal, otherwise they'll only be output to log. True by default.
    :type verbose: bool
    :return: 云顶之弈对局概要数据框。<br>TFT match summary dataframe.
    :rtype: pandas.DataFrame
    '''
    if versionList == None:
        versionList = []
    if infos == None:
        infos = {}
    if log == None:
        log = LogManager()
    current_party: dict[str, Any] = await (await connection.request("GET", "/lol-lobby/v1/parties/player")).json()
    platformId: str = current_party["platformId"]
    match_id: str = f"{platformId}_{matchId}"
    puuidList: list[str] = [puuid] if isinstance(puuid, str) else puuid
    status, TFTGame_summary = await get_game_summary_sgp(connection, sgpSession, match_id, checkLoL = False)
    if status == 200:
        TFTGame_summary_df: pandas.DataFrame = (await sort_TFTGame_summary(connection, TFTGame_summary, queues, TFTAugments, TFTChampions, TFTItems, TFTCompanions, TFTTraits, gameIndex = 1, current_puuid = puuidList, useAllVersions = useAllVersions, versionList = versionList, locale = locale, current_versions = current_versions, unmapped_keys = unmapped_keys, sortStats = False, infos = infos, log = log, verbose = verbose))[0]
    else:
        TFTGame_summary_header_keys: list[str] = list(TFTGame_summary_header.keys())
        TFTGame_summary_data: dict[str, list[Any]] = {key: [] for key in TFTGame_summary_header_keys}
        #数据框列排序（Dataframe column sorting）
        TFTGame_summary_statistics_output_order: list[int] = [40, 19, 55, 46, 47, 43, 33, 34, 35, 38, 52, 53, 49, 36, 50, 42, 54, 41, 39, 44, 45, 23, 24, 25, 150, 148, 149, 203, 206, 209, 155, 153, 154, 212, 215, 218, 160, 158, 159, 221, 224, 227, 165, 163, 164, 230, 233, 236, 170, 168, 169, 239, 242, 245, 175, 173, 174, 248, 251, 254, 180, 178, 179, 257, 260, 263, 185, 183, 184, 266, 269, 272, 190, 188, 189, 275, 278, 281, 195, 193, 194, 284, 287, 290, 200, 198, 199, 293, 296, 299, 61, 57, 58, 59, 60, 68, 64, 65, 66, 67, 75, 71, 72, 73, 74, 82, 78, 79, 80, 81, 89, 85, 86, 87, 88, 96, 92, 93, 94, 95, 103, 99, 100, 101, 102, 110, 106, 107, 108, 109, 117, 113, 114, 115, 116, 124, 120, 121, 122, 123, 131, 127, 128, 129, 130, 138, 134, 135, 136, 137, 145, 141, 142, 143, 144]
        TFTGame_summary_data_organized: dict[str, list[Any]] = {TFTGame_summary_header_keys[i]: TFTGame_summary_data[TFTGame_summary_header_keys[i]] for i in TFTGame_summary_statistics_output_order}
        TFTGame_summary_df = pandas.DataFrame(data = TFTGame_summary_data_organized)
        TFTGame_summary_df = pandas.concat([pandas.DataFrame([TFTGame_summary_header])[TFTGame_summary_df.columns], TFTGame_summary_df], ignore_index = True)
    TFTGame_summary_df = TFTGame_summary_df.transpose()
    return (status, TFTGame_summary, TFTGame_summary_df)
