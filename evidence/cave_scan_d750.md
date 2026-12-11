# Zero-filled cave candidates

- image: `b1010_115a.bin` (20,324,448 bytes)
- virtual base: `0x90020000`
- minimum run: 4,096 bytes

| file offset | VA | size | 4-byte aligned |
| --- | --- | ---: | --- |
| `0x3075ec` | `0x903275ec` | 47,172 | yes |
| `0x1337624` | `0x91357624` | 28,728 | yes |
| `0x304cba` | `0x90324cba` | 9,493 | no |
| `0x734e45` | `0x90754e45` | 7,927 | no |
| `0x31b060` | `0x9033b060` | 7,636 | yes |
| `0xfc6126` | `0x90fe6126` | 7,208 | no |

Candidates only: a zero run does not establish page
permissions, runtime reachability or free RAM.
