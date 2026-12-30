# 隐藏测试依据表

`hidden/test_hidden.py` 有 15 条测试，共 304 个情形；一条测试里任一情形失败即该条失败。每个情形都在代码里带有契约章节号和原句，
下表由脚本从代码生成，并核对了每句原文确实出现在 `docs/CONTRACT.md` 的那一节（忽略反引号、加粗和换行）。

- 题面对应：“When you are done, every statement of the contract holds for all arguments and all states of an index, not only for typical ones. That includes the limits on work in section 8”。
- 定向情形的期望值为手写，并与 `hidden/model.py` 或 `hidden/oracle.py` 核对；这两个模型只凭契约写成，与参考解不共享代码。
- 测试只用契约第 9 节的接口，不依赖模块划分、内部名字或文件格式；工作量按契约第 8 节给出的 `work` 函数计数，与机器快慢无关。
  只有两个“processor time”情形计处理器时间，依据是第 8 节的 60 秒上限；参考解用时约为上限的百分之一。


## `test_01_values_facets`（12 个情形）

| 情形 | 依据 |
|---|---|
| repeated values count a document once | §6 “The count of a bucket is M of the documents of the request with at least one value” |
| ties are in str order | §6 “equal counts by ascending label (in the order of str), and of these the first limit” |
| limit and others | §6 “those with at least one relevant value that falls into none of the returned buckets” |
| min_count | §6 “return the buckets whose count is at least min_count” |
| no bucket is large enough | §6 “return the buckets whose count is at least min_count” |
| others counts a document that is also in a returned bucket | §6 “those with at least one relevant value that falls into none of the returned buckets” |
| no matching document | §6 “total is M of all documents of the request, missing is M of those without a relevant value” |
| min_count applies before limit | §6 “return the buckets whose count is at least min_count” |
| labels are whole values in code point order | §6 “equal counts by ascending label (in the order of str), and of these the first limit” |
| two requests on one field | §6 “requests maps names of the caller's choice to requests” |
| the query restricts the documents | §6 “The documents of a request are those that match the query” |
| no requests give an empty result | §6 “has one Facet under each of these names” |

## `test_02_tree_facets`（14 个情形）

| 情形 | 依据 |
|---|---|
| top level | §6 “the bucket labelled with the node of the value that is one level deeper than under” |
| under a node | §6 “the values that have under as one of their nodes and are deeper than it” |
| second level | §6 “the values that have under as one of their nodes and are deeper than it” |
| under ends in an empty part | §6 “The parts of a string are value.split("/")” |
| a string prefix is not a node | §6 “the values that have under as one of their nodes and are deeper than it” |
| a value equal to under is not deeper | §6 “the values that have under as one of their nodes and are deeper than it” |
| a part in the middle is not a node | §6 “the values that have under as one of their nodes and are deeper than it” |
| limit at the top | §6 “those with at least one relevant value that falls into none of the returned buckets” |
| limit breaks a tie by label | §6 “equal counts by ascending label (in the order of str), and of these the first limit” |
| min_count | §6 “return the buckets whose count is at least min_count” |
| values under one node count once | §6 “The count of a bucket is M of the documents of the request with at least one value” |
| value and child of one node | §6 “the values that have under as one of their nodes and are deeper than it” |
| deep under | §6 “the bucket labelled with the node of the value that is one level deeper than under” |
| branch in the middle of a path | §6 “the bucket labelled with the node of the value that is one level deeper than under” |

## `test_03_range_facets`（12 个情形）

| 情形 | 依据 |
|---|---|
| half open | §6 “A number x lies in a Span if low ≤ x < high; None means no limit.” |
| open low end | §6 “A number x lies in a Span if low ≤ x < high; None means no limit.” |
| open at both ends | §6 “A number x lies in a Span if low ≤ x < high; None means no limit.” |
| overlapping | §6 “Ranges returns all its buckets.” |
| equal spans | §6 “There is one bucket per span, labelled with it, in the order of the request; equal spans have” |
| empty spans | §6 “Ranges returns all its buckets.” |
| no spans | §6 “those with at least one relevant value that falls into none of the returned buckets” |
| request order is kept | §6 “There is one bucket per span, labelled with it, in the order of the request; equal spans have” |
| others and a bucket at once | §6 “those with at least one relevant value that falls into none of the returned buckets” |
| widest span | §6 “A number x lies in a Span if low ≤ x < high; None means no limit.” |
| a range query includes both ends | §4 “matches if the document has a number in the field with low ≤ number ≤ high” |
| gap between spans | §6 “those with at least one relevant value that falls into none of the returned buckets” |

## `test_04_distinct`（12 个情形）

| 情形 | 依据 |
|---|---|
| values | §6 “if the request has distinct=g, the number of different values that the documents in D have” |
| others is a union | §6 “those with at least one relevant value that falls into none of the returned buckets” |
| min_count uses the measure | §6 “return the buckets whose count is at least min_count” |
| limit orders by the measure | §6 “equal counts by ascending label (in the order of str), and of these the first limit” |
| tree | §6 “if the request has distinct=g, the number of different values that the documents in D have” |
| tree under | §6 “A document without a value in g adds nothing; one with several adds them all.” |
| ranges keep buckets that measure zero | §6 “Ranges returns all its buckets.” |
| distinct on the field itself | §6 “if the request has distinct=g, the number of different values that the documents in D have” |
| distinct on the field itself with several values | §6 “A document without a value in g adds nothing; one with several adds them all.” |
| documents without any distinct value | §6 “A document without a value in g adds nothing; one with several adds them all.” |
| zero buckets are dropped and others is empty | §6 “return the buckets whose count is at least min_count” |
| different measures in one call | §6 “if the request has distinct=g, the number of different values that the documents in D have” |

## `test_05_selections`（16 个情形）

| 情形 | 依据 |
|---|---|
| own field is not restricted | §6 “A selection never restricts the requests for its own field” |
| each request drops only its own selection | §6 “A selection never restricts the requests for its own field” |
| below a node | §6 “Below (Keyword): one of the nodes of the value is one of nodes” |
| below is by nodes, not prefixes | §6 “Below (Keyword): one of the nodes of the value is one of nodes” |
| any of several nodes | §6 “Below (Keyword): one of the nodes of the value is one of nodes” |
| within is half open | §6 “A number x lies in a Span if low ≤ x < high; None means no limit.” |
| within several spans | §6 “A document *passes* a selection on a field if at least one of its values in that field fits” |
| empty tuple of values | §6 “A document *passes* a selection on a field if at least one of its values in that field fits” |
| empty tuple of nodes | §6 “A document *passes* a selection on a field if at least one of its values in that field fits” |
| empty tuple of spans | §6 “A document *passes* a selection on a field if at least one of its values in that field fits” |
| a document without the field does not pass | §6 “A document *passes* a selection on a field if at least one of its values in that field fits” |
| selections are combined | §6 “pass the selections on all fields *other than the field of the request*” |
| two requests on the selected field | §6 “A selection never restricts the requests for its own field” |
| a selection on the distinct field restricts | §6 “A selection never restricts the requests for its own field” |
| a ranges request ignores its own selection | §6 “A selection never restricts the requests for its own field” |
| the query still restricts the selected field | §6 “The documents of a request are those that match the query” |

## `test_06_facets_and_the_index`（15 个情形）

| 情形 | 依据 |
|---|---|
| many small segments | §1 “It does not depend on how documents are spread over the buffer and segments” |
| deleted documents | §1 “It does not depend on how documents are spread over the buffer and segments” |
| replaced document | §1 “add for an existing key removes the old document and puts the new one at the end.” |
| merged and then buffered | §1 “It does not depend on how documents are spread over the buffer and segments” |
| replaced after a merge | §1 “add for an existing key removes the old document and puts the new one at the end.” |
| old searcher | §1 “A Searcher is a picture of the state at the moment it was opened.” |
| saved and loaded | §1 “It does not depend on how documents are spread over the buffer and segments” |
| changed after loading | §1 “It does not depend on how documents are spread over the buffer and segments” |
| everything deleted | §1 “It does not depend on how documents are spread over the buffer and segments” |
| one key stored again and again | §1 “An index holds at most one document per key.” |
| merge of a new index | §9 “turns the buffer and all segments into one segment, or none if there is no document” |
| merge after everything was deleted | §9 “turns the buffer and all segments into one segment, or none if there is no document” |
| shipped file with segments | §1 “Files saved by the shipped version of the package stay readable” |
| shipped file that was merged | §1 “Files saved by the shipped version of the package stay readable” |
| shipped file changed and saved again | §1 “Files saved by the shipped version of the package stay readable” |

## `test_07_clauses`（21 个情形）

| 情形 | 依据 |
|---|---|
| must and matching should | §7 “If a Bool is active, those of its must and should that match the document are active too” |
| filter is never active | §7 “its filter and must_not never are” |
| must_not is never active | §7 “its filter and must_not never are” |
| a should that does not match as a whole | §7 “If a Bool is active, those of its must and should that match the document are active too” |
| a should excluded by its own must_not | §7 “If a Bool is active, those of its must and should that match the document are active too” |
| nothing inside a filter is active | §7 “its filter and must_not never are” |
| should next to a filter | §7 “If a Bool is active, those of its must and should that match the document are active too” |
| deeply nested | §7 “If a Bool is active, those of its must and should that match the document are active too” |
| other fields are no clauses | §7 “The clauses are the active queries of the kinds Term, Prefix, Phrase and Near on field.” |
| the other field | §7 “returns pieces of the values of a Text field” |
| only another field matches | §7 “on field” |
| a range is no clause | §7 “on field” |
| equal queries are one clause | §7 “Queries that compare equal are one clause, however often they occur” |
| boosts make two clauses | §7 “queries that differ only in boost are different clauses” |
| kinds make two clauses | §7 “Queries that compare equal are one clause, however often they occur” |
| texts that are analysed alike stay two clauses | §7 “Queries that compare equal are one clause, however often they occur” |
| distance is part of equality | §7 “Queries that compare equal are one clause, however often they occur” |
| score is the sum of boosts | §7 “Its score is the sum of boost over the different clauses that mark at least one of its tokens” |
| the document does not match | §7 “It returns an empty list if there is no document key or it does not match the query” |
| no such document | §7 “It returns an empty list if there is no document key or it does not match the query” |
| an empty Bool has no clauses | §7 “A token is *marked* if a clause marks it.” |

## `test_08_marks`（34 个情形）

| 情形 | 依据 |
|---|---|
| term | §3 “a *word*, the run after str.lower()” |
| term text is not analysed | §4 “matches if the field has the term text. The text is not analysed.” |
| prefix | §7 “Near: every token whose position is in at least one witness.” |
| stopwords have no term | §3 “A token whose word is a stopword has a position but no term.” |
| synonym with a space and capitals | §3 “Entries of synonyms are used as they are: not lowercased, not checked against the stopwords” |
| synonyms of a stopword are not added | §3 “At the position of every token whose word is not in stopwords” |
| synonyms are not expanded again | §3 “Entries of synonyms are used as they are: not lowercased, not checked against the stopwords” |
| a synonym that is a stopword is still a term | §3 “Entries of synonyms are used as they are: not lowercased, not checked against the stopwords” |
| capital dotted I | §3 “a *word*, the run after str.lower()” |
| offsets after a capital dotted I | §3 “offsets in the value as it was given” |
| sharp s is not ss | §3 “a *word*, the run after str.lower()” |
| final sigma | §3 “a *word*, the run after str.lower()” |
| what separates tokens | §3 “the maximal runs of characters for which str.isalnum() is true” |
| overlapping phrase occurrences | §7 “the tokens at the positions s + q1 … s + qn of every occurrence s. (Stopwords inside a phrase” |
| stopword inside a phrase | §7 “the tokens at the positions s + q1 … s + qn of every occurrence s. (Stopwords inside a phrase” |
| phrase that starts with a stopword | §4 “An occurrence is an integer s such that the field has the” |
| phrase of stopwords never matches | §4 “The query matches if n > 0 and there is an occurrence.” |
| phrase across values | §3 “plus 1, plus the gap of the” |
| near with a repeated word | §4 “A witness is a list of pairwise different positions p1 … pn, one for each word” |
| near marks only witnesses | §7 “Near: every token whose position is in at least one witness.” |
| one token for two words | §4 “A witness is a list of pairwise different positions p1 … pn, one for each word” |
| one position cannot serve two words | §4 “A witness is a list of pairwise different positions p1 … pn, one for each word” |
| greedy assignment fails | §4 “A witness is a list of pairwise different positions p1 … pn, one for each word” |
| two terms at one position are one position | §4 “A witness is a list of pairwise different positions p1 … pn, one for each word” |
| synonyms at two positions | §4 “A witness is a list of pairwise different positions p1 … pn, one for each word” |
| bare wildcard skips stopwords | §4 “A word that ends in * *stands for* every term that starts with what is before the” |
| positions of stopwords count for the distance | §3 “A token whose word is a stopword has a position but no term.” |
| witness across a gap | §3 “plus 1, plus the gap of the” |
| gap too wide for the distance | §3 “plus 1, plus the gap of the” |
| a value without tokens adds no gap | §3 “A value without tokens has no effect on positions.” |
| distance beyond the first witness | §7 “Near: every token whose position is in at least one witness.” |
| overlapping witnesses | §7 “Near: every token whose position is in at least one witness.” |
| three equal words | §4 “A witness is a list of pairwise different positions p1 … pn, one for each word” |
| single word with distance zero | §4 “A witness is a list of pairwise different positions p1 … pn, one for each word” |

## `test_09_choice_of_cores`（21 个情形）

| 情形 | 依据 |
|---|---|
| score first | §7 “1. the greatest total score; among these” |
| fewer cores at equal score | §7 “2. the fewest cores; among these” |
| fewer cores beat shorter cores | §7 “2. the fewest cores; among these” |
| one clause in two places scores twice | §7 “1. the greatest total score; among these” |
| shorter core | §7 “3. the smallest total length; among these” |
| shorter core later in the value | §7 “3. the smallest total length; among these” |
| earliest of equals | §7 “4. the earliest: write each choice as the list of its cores” |
| earliest is decided by the end of the first core | §7 “4. the earliest: write each choice as the list of its cores” |
| taking the best core first is wrong | §7 “4. the earliest: write each choice as the list of its cores” |
| length equal to size | §7 “its length, the end of its last token minus the start of its first, is at most size” |
| length one over size | §7 “its length, the end of its last token minus the start of its first, is at most size” |
| a token longer than size | §7 “its length, the end of its last token minus the start of its first, is at most size” |
| every token is too long | §7 “its length, the end of its last token minus the start of its first, is at most size” |
| count is too small | §7 “4. the earliest: write each choice as the list of its cores” |
| count is larger than needed | §7 “2. the fewest cores; among these” |
| a clause counts once in a core | §7 “1. the greatest total score; among these” |
| boosts weigh the clauses | §7 “1. the greatest total score; among these” |
| a core stays in one value | §7 “A core is a run of one or more consecutive tokens of one value” |
| ties across values | §7 “4. the earliest: write each choice as the list of its cores” |
| splitting raises the score | §7 “1. the greatest total score; among these” |
| a core may cut a phrase | §7 “3. the smallest total length; among these” |

## `test_10_fragments_and_render`（17 个情形）

| 情形 | 依据 |
|---|---|
| extends to both sides | §7 “start is the start of the earliest token that starts at or after (start of the core) − r // 2” |
| odd room | §7 “start is the start of the earliest token that starts at or after (start of the core) − r // 2” |
| even room with a spare character | §7 “end is the end of the last token that ends at or before start + size” |
| first token of the value | §7 “end is the end of the last token that ends at or before start + size” |
| unused room is not moved to the left | §7 “start is the start of the earliest token that starts at or after (start of the core) − r // 2” |
| the fragment before blocks the left | §7 “after the end of that fragment” |
| the next core blocks the right | §7 “if there is another core after it in the same value, before the start of that core” |
| left extension ends at the previous fragment | §7 “after the end of that fragment” |
| extension brings further marks | §7 “marks are the pairs (start, end) of all marked tokens in the fragment, in order.” |
| everything is escaped | §7 “its text with html.escape applied, and with before and after” |
| tags are not escaped | §7 “its text with html.escape applied, and with before and after” |
| only the text of the fragment | §7 “its text with html.escape applied, and with before and after” |
| punctuation inside | §7 “its text with html.escape applied, and with before and after” |
| value counts values without tokens | §7 “value is the index of the value among the values of the field” |
| offsets refer to the given value | §7 “its text with html.escape applied, and with before and after” |
| a fragment without marks | §7 “its text with html.escape applied, and with before and after” |
| touching marks | §7 “its text with html.escape applied, and with before and after” |

## `test_11_errors_and_old_interface`（45 个情形）

| 情形 | 依据 |
|---|---|
| refused query: unknown field | §4 “anywhere in the query, whatever the index contains” |
| refused query: term on numbers | §4 “anywhere in the query, whatever the index contains” |
| refused query: prefix on numbers | §4 “anywhere in the query, whatever the index contains” |
| refused query: phrase on keywords | §4 “anywhere in the query, whatever the index contains” |
| refused query: near on keywords | §4 “anywhere in the query, whatever the index contains” |
| refused query: range on text | §4 “anywhere in the query, whatever the index contains” |
| refused query: near without words | §4 “anywhere in the query, whatever the index contains” |
| refused query: near with nine words | §4 “anywhere in the query, whatever the index contains” |
| refused query: negative distance | §4 “anywhere in the query, whatever the index contains” |
| refused query: hidden in must_not and filter | §4 “anywhere in the query, whatever the index contains” |
| refused query: after a must that does not match | §4 “anywhere in the query, whatever the index contains” |
| refused query: in a should that is not needed | §4 “anywhere in the query, whatever the index contains” |
| refused facets: unknown request field | §6 “QueryError is raised for an unknown field or one of the wrong kind in a request” |
| refused facets: values of text | §6 “QueryError is raised for an unknown field or one of the wrong kind in a request” |
| refused facets: tree of numbers | §6 “QueryError is raised for an unknown field or one of the wrong kind in a request” |
| refused facets: ranges of keywords | §6 “QueryError is raised for an unknown field or one of the wrong kind in a request” |
| refused facets: unknown distinct field | §6 “QueryError is raised for an unknown field or one of the wrong kind in a request” |
| refused facets: distinct numbers | §6 “QueryError is raised for an unknown field or one of the wrong kind in a request” |
| refused facets: distinct text | §6 “QueryError is raised for an unknown field or one of the wrong kind in a request” |
| refused facets: limit zero | §6 “QueryError is raised for an unknown field or one of the wrong kind in a request” |
| refused facets: negative tree limit | §6 “QueryError is raised for an unknown field or one of the wrong kind in a request” |
| refused facets: min_count zero | §6 “QueryError is raised for an unknown field or one of the wrong kind in a request” |
| refused facets: tree min_count zero | §6 “QueryError is raised for an unknown field or one of the wrong kind in a request” |
| refused facets: second request is bad | §6 “QueryError is raised for an unknown field or one of the wrong kind in a request” |
| refused facets: unknown selection field | §6 “QueryError is raised for an unknown field or one of the wrong kind in a request” |
| refused facets: any of on numbers | §6 “QueryError is raised for an unknown field or one of the wrong kind in a request” |
| refused facets: below on text | §6 “QueryError is raised for an unknown field or one of the wrong kind in a request” |
| refused facets: within on keywords | §6 “QueryError is raised for an unknown field or one of the wrong kind in a request” |
| refused highlight: unknown field | §7 “QueryError is raised if the field is unknown or not Text, or if size or count is below 1.” |
| refused highlight: keyword field | §7 “QueryError is raised if the field is unknown or not Text, or if size or count is below 1.” |
| refused highlight: number field | §7 “QueryError is raised if the field is unknown or not Text, or if size or count is below 1.” |
| refused highlight: size zero | §7 “QueryError is raised if the field is unknown or not Text, or if size or count is below 1.” |
| refused highlight: count zero | §7 “QueryError is raised if the field is unknown or not Text, or if size or count is below 1.” |
| refused search: limit below 1 | §5 “a limit below 1 raises QueryError” |
| a failed add changes nothing | §2 “add(key, fields) raises DocumentError, and changes nothing” |
| get of a document without values | §2 “get(key) is a new dict with a list of values for each field that has at least one, or None.” |
| single values become lists and keep duplicates | §2 “The values of a field are kept in order; equal ones are kept too.” |
| nothing is shared with the caller | §2 “The index does not share mutable objects with the caller.” |
| equal scores are in state order | §5 “equal scores in the order of the state” |
| limit cuts after ordering | §5 “search(query, limit) returns the first limit matching documents by” |
| term score | §5 “The score is round(weight, 6)” |
| scores do not see deleted documents | §5 “The score is round(weight, 6)” |
| search and count against the model | §5 “The score is round(weight, 6)” |
| delete reports whether the key existed | §2 “delete(key) returns whether the key existed.” |
| words from one to eight and distance zero are fine | §4 “Near(field, words, distance) has 1 to 8 words.” |

## `test_12_work_of_facets`（18 个情形）

| 情形 | 依据 |
|---|---|
| 3000 overlapping spans | §8 “facets takes at most twice the work of a call of count(query) on the same searcher just before it” |
| 3000 overlapping spans with distinct | §8 “facets takes at most twice the work of a call of count(query) on the same searcher just before it” |
| selection of 3000 spans that few numbers pass | §8 “facets takes at most twice the work of a call of count(query) on the same searcher just before it” |
| numbers that are nearly all equal | §8 “facets takes at most twice the work of a call of count(query) on the same searcher just before it” |
| more spans than numbers | §8 “facets takes at most twice the work of a call of count(query) on the same searcher just before it” |
| 30 requests and 30 selections | §8 “facets takes at most twice the work of a call of count(query) on the same searcher just before it” |
| 100 requests and 100 selections | §8 “facets takes at most twice the work of a call of count(query) on the same searcher just before it” |
| 2000 requests and no document | §8 “facets takes at most twice the work of a call of count(query) on the same searcher just before it” |
| 2000 requests, 300 selections and one document | §8 “facets takes at most twice the work of a call of count(query) on the same searcher just before it” |
| 20 matches among 100 000 documents | §8 “It does not depend on how many documents or different values the index has beyond that.” |
| no match among 100 000 documents | §8 “It does not depend on how many documents or different values the index has beyond that.” |
| deep paths in trees | §8 “facets takes at most twice the work of a call of count(query) on the same searcher just before it” |
| thousands of nodes below | §8 “facets takes at most twice the work of a call of count(query) on the same searcher just before it” |
| 30 values times 30 distinct values | §8 “facets takes at most twice the work of a call of count(query) on the same searcher just before it” |
| one value and 300 distinct values | §8 “facets takes at most twice the work of a call of count(query) on the same searcher just before it” |
| a thousand segments | §8 “facets takes at most twice the work of a call of count(query) on the same searcher just before it” |
| nearly all matches were deleted | §8 “It does not depend on how many documents or different values the index has beyond that.” |
| cpu: 50 000 documents and 30 000 spans | §8 “no call that the limits cover, on up to 100 000 documents or tokens, takes more than 60 seconds of processor time, or makes the process grow by more than 1 GB.” |

## `test_13_work_of_marks`（16 个情形）

| 情形 | 依据 |
|---|---|
| 400 prefixes and 400 terms | §8 “highlight takes at most” |
| near: eight words, any distance | §8 “It does not depend on size, on count, on distance or on the number of other documents.” |
| near: eight equal words | §8 “highlight takes at most” |
| near: eight equal words, no witness | §8 “highlight takes at most” |
| near: wildcards for the same tokens | §8 “highlight takes at most” |
| near: wildcards, any distance | §8 “It does not depend on size, on count, on distance or on the number of other documents.” |
| near: one word is almost always missing | §8 “highlight takes at most” |
| near: distances from zero to huge | §8 “It does not depend on size, on count, on distance or on the number of other documents.” |
| near: every token has eight synonyms | §8 “highlight takes at most” |
| every token has sixty synonyms, forty prefixes | §8 “highlight takes at most” |
| 2000 ranges over 5000 numbers | §8 “highlight takes at most” |
| 400 leaves on another field | §8 “highlight takes at most” |
| 2000 leaves under 48 levels | §8 “highlight takes at most” |
| a short document among 100 000 | §8 “It does not depend on size, on count, on distance or on the number of other documents.” |
| a long document with three marks | §8 “It does not depend on size, on count, on distance or on the number of other documents.” |
| a phrase over repeated words | §8 “highlight takes at most” |

## `test_14_work_of_cores`（18 个情形）

| 情形 | 依据 |
|---|---|
| one clause, count 1 | §8 “It does not depend on size, on count, on distance or on the number of other documents.” |
| one clause, count 700 | §8 “It does not depend on size, on count, on distance or on the number of other documents.” |
| one clause, count 2500 | §8 “It does not depend on size, on count, on distance or on the number of other documents.” |
| one clause, count 4999 | §8 “It does not depend on size, on count, on distance or on the number of other documents.” |
| one clause, count 5000 | §8 “It does not depend on size, on count, on distance or on the number of other documents.” |
| one clause, count 10**9 | §8 “It does not depend on size, on count, on distance or on the number of other documents.” |
| one clause, nothing fits | §8 “It does not depend on size, on count, on distance or on the number of other documents.” |
| four clauses, room for three | §8 “It does not depend on size, on count, on distance or on the number of other documents.” |
| four clauses, the short core comes first | §8 “It does not depend on size, on count, on distance or on the number of other documents.” |
| four clauses, any size | §8 “It does not depend on size, on count, on distance or on the number of other documents.” |
| eight clauses, count 300 | §8 “It does not depend on size, on count, on distance or on the number of other documents.” |
| eight clauses with boost 1000 | §8 “It does not depend on size, on count, on distance or on the number of other documents.” |
| boosts 1 and 1000 | §8 “It does not depend on size, on count, on distance or on the number of other documents.” |
| scattered marks | §8 “It does not depend on size, on count, on distance or on the number of other documents.” |
| scattered marks, count 10**9 | §8 “It does not depend on size, on count, on distance or on the number of other documents.” |
| 500 values | §8 “It does not depend on size, on count, on distance or on the number of other documents.” |
| 500 values, count 1 | §8 “It does not depend on size, on count, on distance or on the number of other documents.” |
| cpu: 50 000 marks and count 20 000 | §8 “no call that the limits cover, on up to 100 000 documents or tokens, takes more than 60 seconds of processor time, or makes the process grow by more than 1 GB.” |

## `test_15_random_programs`（33 个情形）

| 情形 | 依据 |
|---|---|
| programs, seeds 0..99 | §1 “Everything a searcher returns is determined by the schema, the state and the arguments” |
| tiny documents, seeds 0..149 | §1 “Everything a searcher returns is determined by the schema, the state and the arguments” |
| medium documents, seeds 0..39 | §1 “Everything a searcher returns is determined by the schema, the state and the arguments” |
| programs, seeds 100..199 | §1 “Everything a searcher returns is determined by the schema, the state and the arguments” |
| tiny documents, seeds 150..299 | §1 “Everything a searcher returns is determined by the schema, the state and the arguments” |
| medium documents, seeds 40..79 | §1 “Everything a searcher returns is determined by the schema, the state and the arguments” |
| programs, seeds 200..299 | §1 “Everything a searcher returns is determined by the schema, the state and the arguments” |
| tiny documents, seeds 300..449 | §1 “Everything a searcher returns is determined by the schema, the state and the arguments” |
| medium documents, seeds 80..119 | §1 “Everything a searcher returns is determined by the schema, the state and the arguments” |
| programs, seeds 300..399 | §1 “Everything a searcher returns is determined by the schema, the state and the arguments” |
| tiny documents, seeds 450..599 | §1 “Everything a searcher returns is determined by the schema, the state and the arguments” |
| medium documents, seeds 120..159 | §1 “Everything a searcher returns is determined by the schema, the state and the arguments” |
| programs, seeds 400..499 | §1 “Everything a searcher returns is determined by the schema, the state and the arguments” |
| tiny documents, seeds 600..749 | §1 “Everything a searcher returns is determined by the schema, the state and the arguments” |
| medium documents, seeds 160..199 | §1 “Everything a searcher returns is determined by the schema, the state and the arguments” |
| programs, seeds 500..599 | §1 “Everything a searcher returns is determined by the schema, the state and the arguments” |
| tiny documents, seeds 750..899 | §1 “Everything a searcher returns is determined by the schema, the state and the arguments” |
| medium documents, seeds 200..239 | §1 “Everything a searcher returns is determined by the schema, the state and the arguments” |
| programs, seeds 600..699 | §1 “Everything a searcher returns is determined by the schema, the state and the arguments” |
| tiny documents, seeds 900..1049 | §1 “Everything a searcher returns is determined by the schema, the state and the arguments” |
| medium documents, seeds 240..279 | §1 “Everything a searcher returns is determined by the schema, the state and the arguments” |
| programs, seeds 700..799 | §1 “Everything a searcher returns is determined by the schema, the state and the arguments” |
| tiny documents, seeds 1050..1199 | §1 “Everything a searcher returns is determined by the schema, the state and the arguments” |
| medium documents, seeds 280..319 | §1 “Everything a searcher returns is determined by the schema, the state and the arguments” |
| programs, seeds 800..899 | §1 “Everything a searcher returns is determined by the schema, the state and the arguments” |
| tiny documents, seeds 1200..1349 | §1 “Everything a searcher returns is determined by the schema, the state and the arguments” |
| medium documents, seeds 320..359 | §1 “Everything a searcher returns is determined by the schema, the state and the arguments” |
| programs, seeds 900..999 | §1 “Everything a searcher returns is determined by the schema, the state and the arguments” |
| tiny documents, seeds 1350..1499 | §1 “Everything a searcher returns is determined by the schema, the state and the arguments” |
| medium documents, seeds 360..399 | §1 “Everything a searcher returns is determined by the schema, the state and the arguments” |
| programs, seeds 1000..1099 | §1 “Everything a searcher returns is determined by the schema, the state and the arguments” |
| tiny documents, seeds 1500..1649 | §1 “Everything a searcher returns is determined by the schema, the state and the arguments” |
| medium documents, seeds 400..439 | §1 “Everything a searcher returns is determined by the schema, the state and the arguments” |
