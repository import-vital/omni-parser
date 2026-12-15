from omni_parser import WebParser

url = "https://itcollege.lviv.ua/"

with WebParser() as parser:
    page = parser.parse_and_show_text(url, reader_mode=False)