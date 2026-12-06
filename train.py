from tools import get_soup
import requests
from bs4 import BeautifulSoup


## 查詢常用站點函式
def get_stations():
    url = "https://www.trc.com.tw/tra-tip-web/tip"
    try:
        soup = get_soup(url)
        lis = soup.find(id="cityHot").find_all("li")
        stations = {li.text.strip(): li.find("button").get("title") for li in lis}

        return stations
    except Exception as e:
        print("錯誤", e)

    return None


## 回傳查詢後的二維串列函式


def get_train_data(startStation, endStation, rideDate, startTime, endTime):
    api_url = "https://www.trc.com.tw/tra-tip-web/tip/tip001/tip112/querybytime"
    data = {
        "_csrf": "e388b5fd-cd49-4063-97ec-18986b207a79",
        "startStation": startStation,
        "endStation": endStation,
        "transfer": "ONE",
        "rideDate": rideDate,
        "startOrEndTime": "true",
        "startTime": startTime,
        "endTime": endTime,
        "trainTypeList": "ALL",
        "queryClassification": "NORMAL",
    }

    print(data)

    resp = requests.post(api_url, data=data)
    soup = BeautifulSoup(resp.text, "lxml")
    trs = soup.find("table", class_="itinerary-controls").find_all(
        "tr", class_="trip-column"
    )

    datas = []

    for tr in trs:
        data = [td.text.strip() for td in tr.find_all("td")]
        train_no = data[0].split("\n")[0]
        datas.append([train_no] + data[1:4] + [data[-4], data[-1]])

    return datas

    return None


stations = get_stations()
print(stations)

print(
    get_train_data(stations["桃園"], stations["彰化"], "2026/11/27", "00:00", "12:00")
)
