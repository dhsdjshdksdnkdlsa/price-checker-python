from app.trackers.okx_announcements import OKXAnnouncementScanner


class FakeHttp:
    async def get_json(self, url, *, params=None, headers=None):
        assert url.endswith("/api/v5/support/announcements")
        assert params == {"page": "1"}
        assert headers == {"Accept-Language": "en-US"}
        return {
            "code": "0",
            "data": [
                {
                    "totalPage": "1",
                    "details": [
                        {
                            "annType": "announcements-campaigns",
                            "title": "Trading rewards campaign",
                            "url": "https://www.okx.com/help/sample-campaign",
                            "pTime": "1796389200000",
                            "businessPTime": "1796389200000",
                        },
                        {
                            "annType": "announcements-new-listings",
                            "title": "OKX listing example",
                            "url": "https://www.okx.com/help/sample-listing",
                            "pTime": "1796389200000",
                        },
                    ],
                }
            ],
        }


async def test_okx_fetch_flattens_official_details_array() -> None:
    scanner = OKXAnnouncementScanner(object(), object(), http=FakeHttp())
    rows = await scanner._fetch()
    assert len(rows) == 2
    campaign = scanner._article(rows[0])
    listing = scanner._article(rows[1])
    assert campaign is not None and campaign.campaign is True
    assert listing is not None and listing.campaign is False
    assert campaign.url.endswith("sample-campaign")
