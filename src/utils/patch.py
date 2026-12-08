import json, os, re, requests, sys
from typing import Any, Iterable, Optional
wd: str = os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")).replace("\\", "/")
os.chdir(wd)
if not wd in sys.path:
    sys.path.append(wd) #确保在“src”文件夹的父级目录运行此代码（Make sure this program is run under the parent folder of the "src" folder）
from src.utils.webRequest import requestUrl
from src.utils.logger import LogManager

class Patch:
    def __init__(self, *parts: Iterable[int | str]): #初始化版本对象（Initializes the patch object）
        '''
        版本类的构造函数。<br>The constructor of `Patch` class.
        
        :param *parts: 一个由正整数组成的可迭代对象，或者是一个仅由整数和英文句点组成的版本号字符串。<br>An iterable object composed of only positive integers or a version string composed of only digital characters and English dots.
        :type *parts: Iterable[int] | str
        '''
        numbers: list[int] = []
        if len(parts) == 1 and isinstance(parts[0], str):
            if parts[0] == "latest":
                numbers = [99, 97] #正式服版本总是视为99.97版本（Latest version is always considered as Patch 99.97）
            elif parts[0] == "pbe":
                numbers = [99, 98] #测试服版本总是视为99.98版本（PBE version is always considered as Patch 99.98）
            else:
                tmp = parts[0].split(".")
                try:
                    numbers = list(map(int, tmp))
                except ValueError:
                    raise ValueError("All parts must be non-negative integers.")
        else:
            for part in parts:
                if isinstance(part, int) and part >= 0:
                    numbers.append(part)
                else:
                    raise ValueError("All parts must be non-negative integers.")
        self.parts: tuple[int, ...] = tuple(numbers)
        
    def __hash__(self) -> int: #使本类成为可哈希类型（Make this class hashable）
        return hash(self.parts)
        
    def __str__(self) -> str: #生成版本字符串（Generate the patch string）
        if self.parts == (99, 97):
            return "latest"
        elif self.parts == (99, 98):
            return "pbe"
        else:
            return ".".join(str(part) for part in self.parts)

    def __repr__(self) -> str: #自我描述（Self description）
        return f'Patch({", ".join(str(part) for part in self.parts)})'

    def __eq__(self, other: Any) -> bool: #重载等号（Overloads the equal sign）
        if not isinstance(other, Patch):
            return False
        return self.parts == other.parts

    def __lt__(self, other: Any) -> bool: #重载小于号（Overloads the less-than sign）
        if not isinstance(other, Patch):
            return NotImplemented
        
        for i in range(max(len(self.parts), len(other.parts))):
            self_part: int = self.parts[i] if i < len(self.parts) else 0
            other_part: int = other.parts[i] if i < len(other.parts) else 0
            if self_part < other_part:
                return True
            elif self_part > other_part:
                return False
        
        return False

    def __gt__(self, other: Any) -> bool: #重载大于号（Overloads the greater-than sign）
        if not isinstance(other, Patch):
            return NotImplemented
        return not (self < other or self == other)

    def __le__(self, other: Any) -> bool: #重载小于等于号（Overloads the less-than-or-equal-to sign）
        if not isinstance(other, Patch):
            return NotImplemented
        return self < other or self == other

    def __ge__(self, other: Any) -> bool: #重载大于等于号（Overloads the greater-than-or-equal-to sign）
        if not isinstance(other, Patch):
            return NotImplemented
        return self > other or self == other

    def __ne__(self, other: Any) -> bool: #重载不等号（Overloads the not-equal-to sign）
        if not isinstance(other, Patch):
            return NotImplemented
        return not self == other
    
    @staticmethod
    def sort(patchList: list[Patch]) -> list[Patch]: #利用插入排序算法对版本列表进行升序排列（Sorts a patch list through the insertion sort algorithm）
        '''
        对版本列表进行升序排列。<br>Sort a list of `Patch` objects in ascending order.
        
        :param patchList: 由版本对象组成的列表。<br>A list of `Patch` objects.
        :type patchList: list[Patch]
        :return: 排序后的版本对象列表。<br>An ordered list of `Patch` objects.
        :rtype: list[Patch]
        '''
        if isinstance(patchList, list) and all(map(lambda x: isinstance(x, Patch), patchList)):
            patchList = patchList[:]
            for i in range(1, len(patchList)):
                tmp = patchList[i] #将第i个元素临时存储（Temporarily stores the i-th element of `patchList`）
                j = i - 1
                while j >= 0 and tmp < patchList[j]: #如果检测到第i个元素比第(j = i - 1)个元素小，就要逐渐减小j，直到找到一个j，使得第j个元素小于第i个元素，此时第j + 1个元素仍然大于第i个元素。把j + 1及以后的元素右移，空出的位置再插入第i个元素（1f an i-th element is detected to be less than the j-th element, namely the (i - 1)th element, then the program decrements j until it finds a j such that the j-th element is less than the i-th element, while the (j + 1)-th element is still greater than the i-the element. Then, shift all elements between the current j-th and i-th elements and insert the i-th elements into the empty space）
                    patchList[j + 1] = patchList[j]
                    j -= 1
                patchList[j + 1] = tmp
            return patchList
        else:
            raise TypeError("The parameter patchList must be a list of Patch objects.")
    
    @staticmethod
    def isPatch(s: str) -> bool:
        '''
        判断一个字符串是不是版本号。<br>Judge whether a string is a version number.
        
        :param s: 任意字符串。<br>Any string.
        :type s: str
        :return: 字符串是不是版本号。<br>Whether a string is a version number.
        :rtype: bool
        '''
        pVersion: re.Pattern[str] = re.compile(r"\d+(\.\d+)+")
        return bool(pVersion.fullmatch(s))

def FindPostPatch(patch: Patch, patchList: list[Patch], include: bool = False, log: Optional[LogManager] = None, verbose: bool = True) -> str: #二分查找某个版本号在CommunityDragon数据库的后一个版本（Binary search for the successive patch of a given patch in the patch list archived in CommunityDragon database）
    '''
    从一个版本对象列表中找到某个版本的后继版本。<br>Find a patch's successive patch among a list.
    
    :param patch: 要寻找的版本对象。可不存在于版本列表中。<br>A `Patch` object to query. It doesn't have to be in `patchList`.
    :type patch: Patch
    :param patchList: 参考版本对象列表。必须是以升序排列的。<br>A reference list of `Patch` object. Must be in ascending order.
    :type patchList: list[Patch]
    :param include: 在遇到相同的版本时，是否返回。默认为假。<br>When a same patch is encountered, whether to return it. False by default.
    :type include: bool
    :param log: 日志管理对象。如果未指定，则使用传统的输入和打印函数。<br>A LogManager object. If unspecified, traditional `input` and `print` functions will be used instead.
    :type log: LogManager
    :param verbose: 日志管理对象的`logPrint`方法的参数之一，表示是否开启终端输出。如果值为真，则在终端输出提示，否则只输出到日志中。默认为真。<br>One of parameters of `logPrint` method of a LogManager object, which means whether to enable terminal output. If the value is True, hints will be printed into terminal, otherwise they'll only be output to log. True by default.
    :type verbose: bool
    :return: 待寻找的版本对象的后继版本字符串。<br>A string of the successive patch of the queried `Patch` object.
    :rtype: str
    '''
    if log is None:
        log = LogManager()
    logPrint = log.logPrint
    leftIndex: int = 0
    rightIndex: int = len(patchList) - 1
    count: int = 0 #函数调试阶段的保护机制（A protecion mechanism during rebugging this function）
    while leftIndex < rightIndex:
        mid: int = (leftIndex + rightIndex) // 2
        # logPrint("[" + str(count) + "]", leftIndex, mid, rightIndex, verbose = verbose)
        count += 1
        if patchList[mid] > patch:
            rightIndex = mid - 1
        elif patchList[mid] < patch:
            leftIndex = mid + 1
        else:
            if include:
                return str(patchList[mid])
            else:
                leftIndex = mid + 1
        if count >= 15:
            logPrint("程序即将进入死循环！请检查算法！\nThe program is stepping into a dead loop! Please check the algorithm!", verbose = verbose)
            return "NaN"
    if patchList[leftIndex] > patch:
        return str(patchList[leftIndex])
    else:
        logPrint("后继版本不存在。将返回测试版本。\nThe successive version doesn't exist. Public Beta version will be returned.", verbose = verbose)
        return "pbe"

def FindPrevPatch(patch: Patch, patchList: list[Patch], include: bool = False, log: Optional[LogManager] = None, verbose: bool = True) -> str: #二分查找某个版本号在CommunityDragon数据库的前一个版本（Binary search for the precedent patch of a given patch in the patch list archived in CommunityDragon database）
    '''
    从一个版本对象列表中找到某个版本的前驱版本。<br>Find a patch's predecessive patch among a list.
    
    :param patch: 要寻找的版本对象。可不存在于版本列表中。<br>A `Patch` object to query. It doesn't have to be in `patchList`.
    :type patch: Patch
    :param patchList: 参考版本对象列表。必须是以升序排列的。<br>A reference list of `Patch` object. Must be in ascending order.
    :type patchList: list[Patch]
    :param include: 在遇到相同的版本时，是否返回。默认为假。<br>When a same patch is encountered, whether to return it. False by default.
    :type include: bool
    :param log: 日志管理对象。如果未指定，则使用传统的输入和打印函数。<br>A LogManager object. If unspecified, traditional `input` and `print` functions will be used instead.
    :type log: LogManager
    :param verbose: 日志管理对象的`logPrint`方法的参数之一，表示是否开启终端输出。如果值为真，则在终端输出提示，否则只输出到日志中。默认为真。<br>One of parameters of `logPrint` method of a LogManager object, which means whether to enable terminal output. If the value is True, hints will be printed into terminal, otherwise they'll only be output to log. True by default.
    :type verbose: bool
    :return: 待寻找的版本对象的前驱版本字符串。<br>A string of the predecessive patch of the queried `Patch` object.
    :rtype: str
    '''
    if log is None:
        log = LogManager()
    logPrint = log.logPrint
    leftIndex: int = 0
    rightIndex: int = len(patchList) - 1
    count: int = 0 #函数调试阶段的保护机制（A protecion mechanism during rebugging this function）
    while leftIndex < rightIndex:
        count += 1
        mid = (leftIndex + rightIndex) // 2
        # logPrint("[" + str(count) + "]", leftIndex, mid, rightIndex, verbose = verbose)
        if patchList[mid] > patch:
            rightIndex = mid - 1
        elif patchList[mid] < patch:
            leftIndex = mid + 1
        else:
            if include:
                return str(patchList[mid])
            else:
                rightIndex = mid - 1
        if count >= 15:
            logPrint("程序即将进入死循环！请检查算法！\nThe program is stepping into a dead loop! Please check the algorithm!", verbose = verbose)
            return "NaN"
    if patchList[rightIndex] < patch:
        return str(patchList[rightIndex])
    else:
        logPrint("前驱版本不存在。\nThe predecessor version doesn't exit.", verbose = verbose)
        return "0.0"

def get_ddragon_versionList(session: Optional[requests.Session] = None, log: Optional[LogManager] = None) -> tuple[list[str], bool]:
    '''
    获取DataDragon数据库的版本列表。<br>Get the version list of DataDragon database.
    
    :param session: 网络请求会话。<br>Web request session.
    :type session: requests.Session
    :param log: 日志管理对象。如果未指定，则使用传统的输入和打印函数。<br>A LogManager object. If unspecified, traditional `input` and `print` functions will be used instead.
    :type log: LogManager
    '''
    if session == None:
        session = requests.Session()
    if log == None:
        log = LogManager()
    logPrint = log.logPrint
    version_url: str = "https://ddragon.leagueoflegends.com/api/versions.json"
    source, status, session = requestUrl("GET", version_url, session = session, log = log)
    if status == 200:
        versionList_fetched: bool = True
        versions: list[str] = source.json()
    else:
        versionList_fetched = False
        if status == -1:
            logPrint("版本信息获取失败！\nVersion information capture failed!")
        elif status in {403, 404}:
            logPrint("版本信息文件不存在！\nVersion file not found!")
        else:
            logPrint("版本信息获取异常。\nAn error occurred when the program was trying to fetch the versions.")
        versions = []
    return (versions, versionList_fetched)

def get_cdragon_patchList(session: Optional[requests.Session] = None, log: Optional[LogManager] = None) -> tuple[list[str], bool]:
    '''
    获取CommunityDragon数据库的版本列表。<br>Get the version list of CommunityDragon database.
    
    :param session: 网络请求会话。<br>Web request session.
    :type session: requests.Session
    :param log: 日志管理对象。如果未指定，则使用传统的输入和打印函数。<br>A LogManager object. If unspecified, traditional `input` and `print` functions will be used instead.
    :type log: LogManager
    '''
    if session == None:
        session = requests.Session()
    if log == None:
        log = LogManager()
    logPrint = log.logPrint
    source, status, session = requestUrl("GET", "https://raw.communitydragon.org/json", session = session, log = log) #对应于DataDragon数据库的版本，下面从CommunityDragons数据库主页获取可用版本（Corresponding to getting patches DataDragon database, the following code get the available patches in CommunityDragon database through its homepage）
    if status == 200:
        patchList_fetched: bool = True
        cdragon_homepage_json: list[dict[str, Any]] = source.json()
        patch_re: re.Pattern[str] = re.compile(r"[0-9]+\.[0-9]+")
        patches_cdragon: list[Any] = []
        for record in cdragon_homepage_json:
            if record["type"] == "directory":
                matchedLine = patch_re.search(record["name"])
                if matchedLine:
                    matchedPatch: str = matchedLine.group()
                    patches_cdragon.append(matchedPatch)
        patches_cdragon = list(map(Patch, patches_cdragon))
        patches_cdragon.sort(reverse = True)
        patches_cdragon = list(map(str, patches_cdragon))
        patches_cdragon.insert(0, "pbe")
        patches_cdragon.insert(0, "latest")
    else:
        patchList_fetched = False
        if status == -1:
            logPrint("CommunityDragon数据库主页访问失败！\nAccess to CommunityDragon database homepage failed!")
        elif status == 404:
            logPrint("CommunityDragon数据库主页不存在！可能它已经变更了。请联系作者修复程序。\nCommunityDragon database homepage not found! Maybe it's changed. Please contact the author and ask for a repair.")
        else:
            logPrint("CommunityDragon数据库主页获取异常。\nAn error occurred when the program was trying to fetch CommunityDragon database homapage.")
        patches_cdragon = []
    return (patches_cdragon, patchList_fetched)
