"""
LDBC SNB Interactive complex queries IC1-IC14 on Relate.

IC1-IC14 run neo4j/query.py's Cypher text and parameters unchanged, on a read-only connection to
the store built by build_graph.py. Dates are stored as the CSV's ISO strings, as for Neo4j, so
date parameters are passed as strings in the same format.

Fixed parameters use local SF1 person IDs and IC3 countries; other values follow
the official examples. Each query uses one fixture, not a generated workload.
"""

import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import relate
from dotenv import load_dotenv

load_dotenv()

RELATE_DB_PATH = Path(os.environ.get("RELATE_DB_PATH", Path(__file__).resolve().parent / "ldbc_snb_sf1.relate"))
# Queries running longer than this fail instead of being timed.
QUERY_TIMEOUT_SECONDS = float(os.environ.get("QUERY_TIMEOUT_SECONDS", "10"))


def connect() -> relate.Connection:
    conn = relate.connect(str(RELATE_DB_PATH), read_only=True)
    conn.statement_timeout = QUERY_TIMEOUT_SECONDS
    return conn


def _execute(conn: relate.Connection, name: str, query: str, params: dict[str, Any]) -> list[dict[str, Any]]:
    try:
        return [dict(row) for row in conn.execute(query, params)]
    except relate.OperationalError as e:
        if getattr(e, "kind", None) == "StatementTimeout":
            raise TimeoutError(f"{name} exceeded {QUERY_TIMEOUT_SECONDS:g} s") from e
        raise


def csv_timestamp(value: datetime) -> str:
    "Format UTC timestamps like the CSV strings stored by Neo4j."
    return value.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "+0000"


def _params(params: dict[str, Any]) -> dict[str, Any]:
    return {k: csv_timestamp(v) if isinstance(v, datetime) else v for k, v in params.items()}


def run_query1(conn: relate.Connection):
    "IC1. Transitive friends with certain name"
    params = {"personId": 1131, "firstName": "Jose"}
    query = """
        MATCH (p:Person {ID: $personId}), (friend:Person {firstName: $firstName})
        WHERE NOT p = friend
        WITH p, friend
        MATCH path = shortestPath((p)-[:knows*1..3]-(friend))
        WITH min(length(path)) AS distance, friend
        ORDER BY distance ASC, friend.lastName ASC, friend.ID ASC
        LIMIT 20

        MATCH (friend)-[:personIsLocatedIn]->(friendCity:Place)
        OPTIONAL MATCH (friend)-[studyAt:studyAt]->(uni:Organisation)-[:organisationIsLocatedIn]->(uniCity:Place)
        WITH friend, collect(
            CASE WHEN uni IS NULL THEN null
                ELSE [uni.name, studyAt.classYear, uniCity.name]
            END) AS unis, friendCity, distance

        OPTIONAL MATCH (friend)-[workAt:workAt]->(company:Organisation)-[:organisationIsLocatedIn]->(companyCountry:Place)
        WITH friend, collect(
            CASE WHEN company IS NULL THEN null
                ELSE [company.name, workAt.workFrom, companyCountry.name]
            END) AS companies, unis, friendCity, distance

        RETURN
            friend.ID AS friendId,
            friend.lastName AS friendLastName,
            distance AS distanceFromPerson,
            friend.birthday AS friendBirthday,
            friend.creationDate AS friendCreationDate,
            friend.gender AS friendGender,
            friend.browserUsed AS friendBrowserUsed,
            friend.locationIP AS friendLocationIp,
            friendCity.name AS friendCityName,
            unis AS friendUniversities,
            companies AS friendCompanies
        ORDER BY distanceFromPerson ASC, friendLastName ASC, friendId ASC
        LIMIT 20
    """
    return _execute(conn, "IC1", query, _params(params))


def run_query2(conn: relate.Connection):
    "IC2. Recent messages by your friends"
    params = {"personId": 1131, "maxDate": datetime(2010, 10, 16, 12, tzinfo=timezone.utc)}
    query = """
        MATCH (:Person {ID: $personId})-[:knows]-(friend:Person)<-[:postHasCreator|commentHasCreator]-(message)
        WHERE message.creationDate <= $maxDate
        RETURN
            friend.ID AS personId,
            friend.firstName AS personFirstName,
            friend.lastName AS personLastName,
            message.ID AS postOrCommentId,
            coalesce(message.content, message.imageFile) AS postOrCommentContent,
            message.creationDate AS postOrCommentCreationDate
        ORDER BY postOrCommentCreationDate DESC, postOrCommentId ASC
        LIMIT 20
    """
    return _execute(conn, "IC2", query, _params(params))


def run_query3(conn: relate.Connection):
    "IC3. Friends and friends of friends that have been to given countries"
    params = {
        'personId': 1131,
        'countryXName': 'Panama',
        'countryYName': 'South_Africa',
        'startDate': datetime(2010, 6, 1, 12, tzinfo=timezone.utc),
        'endDate': datetime(2010, 6, 29, 12, tzinfo=timezone.utc),
    }
    query = """
        MATCH (countryX:Place {name: $countryXName, type: "country"}),
              (countryY:Place {name: $countryYName, type: "country"}),
              (person:Person {ID: $personId})
        WITH person, countryX, countryY
        LIMIT 1
        MATCH (city:Place {type: "city"})-[:isPartOf]->(country:Place)
        WHERE country IN [countryX, countryY]
        WITH person, countryX, countryY, collect(city) AS cities
        MATCH (person)-[:knows*1..2]-(friend)-[:personIsLocatedIn]->(city)
        WHERE NOT person = friend AND NOT city IN cities
        WITH DISTINCT friend, countryX, countryY
        MATCH (friend)<-[:postHasCreator|commentHasCreator]-(message),
              (message)-[:postIsLocatedIn|commentIsLocatedIn]->(country)
        WHERE $endDate > message.creationDate >= $startDate AND
              country IN [countryX, countryY]
        WITH friend,
             CASE WHEN country = countryX THEN 1 ELSE 0 END AS messageX,
             CASE WHEN country = countryY THEN 1 ELSE 0 END AS messageY
        WITH friend, sum(messageX) AS xCount, sum(messageY) AS yCount
        WHERE xCount > 0 AND yCount > 0
        RETURN friend.ID AS friendId,
               friend.firstName AS friendFirstName,
               friend.lastName AS friendLastName,
               xCount,
               yCount,
               xCount + yCount AS xyCount
        ORDER BY xyCount DESC, friendId ASC
        LIMIT 20
    """
    return _execute(conn, "IC3", query, _params(params))


def run_query4(conn: relate.Connection):
    "IC4. New topics"
    params = {
        'personId': 1131,
        'startDate': datetime(2010, 6, 1, tzinfo=timezone.utc),
        'endDate': datetime(2010, 6, 30, tzinfo=timezone.utc),
    }
    query = """
        MATCH (person:Person {ID: $personId})-[:knows]-(friend:Person),
              (friend)<-[:postHasCreator]-(post:Post)-[:postHasTag]->(tag)
        WITH DISTINCT tag, post
        WITH tag,
             CASE WHEN $startDate <= post.creationDate < $endDate THEN 1 ELSE 0 END AS valid,
             CASE WHEN post.creationDate < $startDate THEN 1 ELSE 0 END AS inValid
        WITH tag, sum(valid) AS postCount, sum(inValid) AS inValidPostCount
        WHERE postCount > 0 AND inValidPostCount = 0
        RETURN tag.name AS tagName, postCount
        ORDER BY postCount DESC, tagName ASC
        LIMIT 10
    """
    return _execute(conn, "IC4", query, _params(params))


def run_query5(conn: relate.Connection):
    "IC5. New groups"
    params = {"personId": 1131, "minDate": datetime(2010, 11, 1, 12, tzinfo=timezone.utc)}
    query = """
        MATCH (person:Person {ID: $personId})-[:knows*1..2]-(friend)
        WHERE NOT person = friend
        WITH DISTINCT friend
        MATCH (friend)<-[membership:hasMember]-(forum)
        WHERE membership.joinDate > $minDate
        WITH forum, collect(friend) AS friends
        OPTIONAL MATCH (friend)<-[:postHasCreator]-(post)<-[:containerOf]-(forum)
        WHERE friend IN friends
        WITH forum, count(post) AS postCount
        RETURN forum.title AS forumName, postCount
        ORDER BY postCount DESC, forum.ID ASC
        LIMIT 20
    """
    return _execute(conn, "IC5", query, _params(params))


def run_query6(conn: relate.Connection):
    "IC6. Tag co-occurrence"
    params = {"personId": 1131, "tagName": "Carl_Gustaf_Emil_Mannerheim"}
    query = """
        MATCH (knownTag:Tag {name: $tagName})
        WITH knownTag.ID AS knownTagId

        MATCH (person:Person {ID: $personId})-[:knows*1..2]-(friend)
        WHERE NOT person = friend
        WITH knownTagId, collect(DISTINCT friend) AS friends
        UNWIND friends AS f
            MATCH (f)<-[:postHasCreator]-(post:Post),
                  (post)-[:postHasTag]->(t:Tag {ID: knownTagId}),
                  (post)-[:postHasTag]->(tag:Tag)
            WHERE NOT t = tag
            WITH tag.name AS tagName, count(post) AS postCount
        RETURN tagName, postCount
        ORDER BY postCount DESC, tagName ASC
        LIMIT 10
    """
    return _execute(conn, "IC6", query, _params(params))


def run_query7(conn: relate.Connection):
    "IC7. Recent likers"
    params = {"personId": 1131}
    query = """
        MATCH (person:Person {ID: $personId})<-[:postHasCreator|commentHasCreator]-(message)<-[like:likePost|likeComment]-(liker:Person)
        WITH liker, message, like.creationDate AS likeTime, person
        ORDER BY likeTime DESC, message.ID ASC
        WITH liker, head(collect({msg: message, likeTime: likeTime})) AS latestLike, person
        RETURN
            liker.ID AS personId,
            liker.firstName AS personFirstName,
            liker.lastName AS personLastName,
            latestLike.likeTime AS likeCreationDate,
            latestLike.msg.ID AS commentOrPostId,
            coalesce(latestLike.msg.content, latestLike.msg.imageFile) AS commentOrPostContent,
            toInteger(duration.inSeconds(datetime(latestLike.msg.creationDate), datetime(latestLike.likeTime)).seconds / 60.0) AS minutesLatency,
            NOT ((liker)-[:knows]-(person)) AS isNew
        ORDER BY likeCreationDate DESC, personId ASC
        LIMIT 20
    """
    return _execute(conn, "IC7", query, _params(params))


def run_query8(conn: relate.Connection):
    "IC8. Recent replies"
    params = {"personId": 1131}
    query = """
        MATCH (start:Person {ID: $personId})<-[:postHasCreator|commentHasCreator]-()<-[:replyOfPost|replyOfComment]-(comment:Comment)-[:commentHasCreator]->(person:Person)
        RETURN
            person.ID AS personId,
            person.firstName AS personFirstName,
            person.lastName AS personLastName,
            comment.creationDate AS commentCreationDate,
            comment.ID AS commentId,
            comment.content AS commentContent
        ORDER BY commentCreationDate DESC, commentId ASC
        LIMIT 20
    """
    return _execute(conn, "IC8", query, _params(params))


def run_query9(conn: relate.Connection):
    "IC9. Recent messages by friends or friends of friends"
    params = {"personId": 1131, "maxDate": datetime(2010, 11, 16, 12, tzinfo=timezone.utc)}
    query = """
        MATCH (root:Person {ID: $personId})-[:knows*1..2]-(friend:Person)
        WHERE NOT friend = root
        WITH collect(DISTINCT friend) AS friends
        UNWIND friends AS friend
            MATCH (friend)<-[:postHasCreator|commentHasCreator]-(message)
            WHERE message.creationDate < $maxDate
        RETURN
            friend.ID AS personId,
            friend.firstName AS personFirstName,
            friend.lastName AS personLastName,
            message.ID AS commentOrPostId,
            coalesce(message.content, message.imageFile) AS commentOrPostContent,
            message.creationDate AS commentOrPostCreationDate
        ORDER BY commentOrPostCreationDate DESC, commentOrPostId ASC
        LIMIT 20
    """
    return _execute(conn, "IC9", query, _params(params))


def run_query10(conn: relate.Connection):
    "IC10. Friend recommendation"
    params = {"personId": 1131, "month": 5}
    query = """
        MATCH (person:Person {ID: $personId})-[:knows*2..2]-(friend),
              (friend)-[:personIsLocatedIn]->(city:Place)
        WHERE NOT friend = person AND
              NOT (friend)-[:knows]-(person)
        WITH person, city, friend, date(friend.birthday) AS birthday
        WHERE (birthday.month = $month AND birthday.day >= 21) OR
              (birthday.month = ($month % 12) + 1 AND birthday.day < 22)
        WITH DISTINCT friend, city, person
        OPTIONAL MATCH (friend)<-[:postHasCreator]-(post:Post)
        WITH friend, city, collect(post) AS posts, person
        WITH friend,
             city,
             size(posts) AS postCount,
             size([p IN posts WHERE (p)-[:postHasTag]->()<-[:hasInterest]-(person)]) AS commonPostCount
        RETURN friend.ID AS personId,
               friend.firstName AS personFirstName,
               friend.lastName AS personLastName,
               commonPostCount - (postCount - commonPostCount) AS commonInterestScore,
               friend.gender AS personGender,
               city.name AS personCityName
        ORDER BY commonInterestScore DESC, personId ASC
        LIMIT 10
    """
    return _execute(conn, "IC10", query, _params(params))


def run_query11(conn: relate.Connection):
    "IC11. Job referral"
    params = {"personId": 1131, "countryName": "Hungary", "workFromYear": 2011}
    query = """
        MATCH (person:Person {ID: $personId})-[:knows*1..2]-(friend:Person)
        WHERE NOT (person = friend)
        WITH DISTINCT friend
        MATCH (friend)-[workAt:workAt]->(company:Organisation)-[:organisationIsLocatedIn]->(:Place {name: $countryName})
        WHERE workAt.workFrom < $workFromYear
        RETURN
            friend.ID AS personId,
            friend.firstName AS personFirstName,
            friend.lastName AS personLastName,
            company.name AS organizationName,
            workAt.workFrom AS organizationWorkFromYear
        ORDER BY organizationWorkFromYear ASC, personId ASC, organizationName DESC
        LIMIT 10
    """
    return _execute(conn, "IC11", query, _params(params))


def run_query12(conn: relate.Connection):
    "IC12. Expert search"
    params = {"personId": 1131, "tagClassName": "Monarch"}
    query = """
        MATCH (tag:Tag)-[:hasType|isSubclassOf*0..]->(baseTagClass:Tagclass)
        WHERE tag.name = $tagClassName OR baseTagClass.name = $tagClassName
        WITH collect(tag.ID) AS tags
        MATCH (:Person {ID: $personId})-[:knows]-(friend:Person)<-[:commentHasCreator]-(comment:Comment)-[:replyOfPost]->(:Post)-[:postHasTag]->(tag:Tag)
        WHERE tag.ID IN tags
        RETURN
            friend.ID AS personId,
            friend.firstName AS personFirstName,
            friend.lastName AS personLastName,
            collect(DISTINCT tag.name) AS tagNames,
            count(DISTINCT comment) AS replyCount
        ORDER BY replyCount DESC, personId ASC
        LIMIT 20
    """
    return _execute(conn, "IC12", query, _params(params))


def run_query13(conn: relate.Connection):
    "IC13. Single shortest path"
    params = {"person1Id": 1131, "person2Id": 19791209300775}
    query = """
        MATCH
            (person1:Person {ID: $person1Id}),
            (person2:Person {ID: $person2Id}),
            path = shortestPath((person1)-[:knows*]-(person2))
        RETURN
            CASE path IS NULL
                WHEN true THEN -1
                ELSE length(path)
            END AS shortestPathLength
    """
    return _execute(conn, "IC13", query, _params(params))


def run_query14(conn: relate.Connection):
    "IC14. Trusted connection paths"
    params = {"person1Id": 1131, "person2Id": 19791209300775}
    query = """
        MATCH path = allShortestPaths((person1:Person {ID: $person1Id})-[:knows*0..]-(person2:Person {ID: $person2Id}))
        WITH collect(path) AS paths
        UNWIND paths AS path
        WITH path, relationships(path) AS rels_in_path
        WITH
            [n IN nodes(path) | n.ID] AS personIdsInPath,
            [r IN rels_in_path |
                reduce(w = 0.0, v IN [
                    (a:Person)<-[:commentHasCreator]-(:Comment)-[:replyOfPost]->(:Post)-[:postHasCreator]->(b:Person)
                    WHERE (a.ID = startNode(r).ID AND b.ID = endNode(r).ID) OR (a.ID = endNode(r).ID AND b.ID = startNode(r).ID)
                    | 1.0] | w + v)
            ] AS weight1,
            [r IN rels_in_path |
                reduce(w = 0.0, v IN [
                    (a:Person)<-[:commentHasCreator]-(:Comment)-[:replyOfComment]->(:Comment)-[:commentHasCreator]->(b:Person)
                    WHERE (a.ID = startNode(r).ID AND b.ID = endNode(r).ID) OR (a.ID = endNode(r).ID AND b.ID = startNode(r).ID)
                    | 0.5] | w + v)
            ] AS weight2
        WITH
            personIdsInPath,
            reduce(w = 0.0, v IN weight1 | w + v) AS w1,
            reduce(w = 0.0, v IN weight2 | w + v) AS w2
        RETURN personIdsInPath, (w1 + w2) AS pathWeight
        ORDER BY pathWeight DESC
    """
    return _execute(conn, "IC14", query, _params(params))


QUERIES = {
    1: run_query1,
    2: run_query2,
    3: run_query3,
    4: run_query4,
    5: run_query5,
    6: run_query6,
    7: run_query7,
    8: run_query8,
    9: run_query9,
    10: run_query10,
    11: run_query11,
    12: run_query12,
    13: run_query13,
    14: run_query14,
}


def main() -> None:
    conn = connect()
    for n, func in QUERIES.items():
        print(f"IC{n}:", func(conn))
    conn.close()


if __name__ == "__main__":
    main()
