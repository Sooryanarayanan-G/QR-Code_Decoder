    /* what this decoder does
    - Find the version v from the side length N. If N != 17 + 4v, fail.
    - checks v is in [1,40]
    - 

    */

    #include <iostream>
    #include <vector>
    #include <string>
    #include <utility>
    #include <unordered_map>
    #include <bitset>
    #include <algorithm>
    #include <climits>
    #include <cstdint>
    #include <algorithm>
    #include <cmath>
    #include <stdexcept>
    #include "decoder.h"

    typedef std::vector<std::vector<std::vector<uint8_t>>> datacodeword;

    class Decoder {
        private:
            int version;
            int mask;
            int errorCorrectionLvl;
            std::vector<std::vector<int>> qrcode;
            std::vector<std::vector<bool>> map;
            std::unordered_map<int, std::vector<int>> formatInfoTable;

            // vector of the form [f0, f1, ... , f14]
            std::vector<int> GetFormatInfoFirstCopy() {
                std::vector<int> firstCopy;
                for (int i = 0; i <= 5; i++) 
                    firstCopy.push_back(qrcode[i][8]);
                firstCopy.push_back(qrcode[7][8]);
                firstCopy.push_back(qrcode[8][8]);
                firstCopy.push_back(qrcode[8][7]);
                for (int i = 9; i <= 14; i++) 
                    firstCopy.push_back(qrcode[8][14-i]);
                return firstCopy;
            }

            // vector of the form [f0, f1, ... , f14]
            std::vector<int> GetFormatInfoSecondCopy() {
                std::vector<int> secondCopy;
                int N = qrcode.size();
                for (int i = 0; i <= 5; i++) 
                    secondCopy.push_back(qrcode[8][N-1-i]);
                secondCopy.push_back(qrcode[8][N-7]);
                secondCopy.push_back(qrcode[8][N-8]);
                secondCopy.push_back(qrcode[N-7][8]);
                for (int i = 9; i <= 14; i++) 
                    secondCopy.push_back(qrcode[N-15+i][8]);
                return secondCopy;
            }

            std::pair<std::vector<int>, std::vector<int>> GetFormatBits() {
                std::vector<int> firstCopy = GetFormatInfoFirstCopy();
                std::vector<int> secondCopy = GetFormatInfoSecondCopy();
                return {firstCopy, secondCopy};
            }

            std::bitset<15> DivideGF(std::bitset<15> n) {
                std::bitset<15> rem = n;
                // int count = 0;
                while (true) {
                    // count++;
                    // std::cout << "before "<< rem << "\n";
                    int firstOneN = -1;
                    for (int i = 14; i >= 0; i--) {
                        if (rem.test(i) == 1) { 
                            firstOneN = i;
                            break;
                        }
                    }
                    if (firstOneN < 10) return rem;
                    else {
                        // std::cout << firstOneN << "\n";
                        rem = rem ^ (std::bitset<15>)(GENERATOR.to_ullong() << (firstOneN-10));
                        // std::cout << "after "<< rem << "\n";
                    }
                }
            }

            std::vector<int> EncodeFormatInfo(int i) {
                std::bitset<15> zeroAppendedBits(i << 10); 
                std::bitset<15> checkBits = DivideGF(zeroAppendedBits);
                zeroAppendedBits = zeroAppendedBits ^ checkBits ^ CONSTANT;

                std::vector<int> res;
                for (int i = 0; i < 15; i++) {
                    res.push_back((int) zeroAppendedBits[i]);
                }

                return res;
            }

            void GenerateFormatInfoTable() {
                for (int i = 0; i < 32; i++) {
                    formatInfoTable[i] = EncodeFormatInfo(i);
                }
            }

            int GetHammingDist(std::vector<int> v1, std::vector<int> v2) {
                int dist = 0;
                if (v1.size() != v2.size()) {
                    std::cout << "Error\n";
                    return -1;
                }
                for (int i = 0; i < v1.size(); i++)
                    if (v1[i] != v2[i])
                        dist++;
                
                return dist;
            }

            void SetDataMaskMap() {
                int N = 17 + 4 * version;
                std::vector<std::vector<bool>> map(N, std::vector<bool>(N, false));
                
                // Mark finder patterns with separator 8x8 on three corners
                for (int i = 0; i < 8; i++) {
                    for (int j = 0; j < 8; j++) {
                        map[i][j] = true;
                        map[i+N-8][j] = true;
                        map[i][j+N-8] = true;
                    }
                }

                // Mark alignment patterns without overlapping finder patterns
                std::vector<int> alignmentCenters = alignmentPatternPositions[version];
                for (auto r: alignmentCenters) {
                    for (auto c: alignmentCenters) {
                        if (r == -1 || c == -1 ||map[r-2][c-2] || map[r+2][c-2] || map[r-2][c+2] || map[r+2][c+2])
                            continue;
                        for (int i = r-2; i <= r+2; i++) {
                            for (int j = c-2; j <= c+2; j++) {
                                map[i][j] = true;
                            }
                        }
                    }
                }

                // Mark timing patterns
                for (int i = 8; i < N-8; i++) {
                    map[i][6] = true;
                    map[6][i] = true;
                }

                // Add dark module
                map[N-8][8] = true;

                // Mark area of format information
                for (int i = 0; i <= 8; i++) {
                    map[8][i] = true;
                    map[i][8] = true;
                    if (N-8+i >= N) continue;
                    map[8][N-8+i] = true;
                    map[N-8+i][8] = true;
                }

                // version info
                if (version >= 7) {
                    for (int i = N-11; i < N-8; i++) {
                        for (int j = 0; j < 6; j++) {
                            map[i][j] = true;
                            map[j][i] = true;
                        }
                    }
                }

                this->map = map;
            }

            bool CheckMaskCondition(int r, int c) {
                switch (mask)
                {
                    case 0:
                        return (r + c) % 2 == 0;
                    case 1:
                        return r % 2 == 0;
                    case 2:
                        return c % 3 == 0;
                    case 3:
                        return (r + c) % 3 == 0;
                    case 4:
                        return (r/2 + c/3) % 2 == 0;
                    case 5:
                        return ((r * c) % 2) + ((r * c) % 3) == 0;
                    case 6:
                        return (((r * c) % 2) + ((r * c) % 3)) % 2 == 0;
                    case 7:
                        return (((r + c) % 2) + ((r * c) % 3)) % 2 == 0;
                }
                return true;
            }

            bool isDataModule(int r, int c) {
                return map[r][c] == false;
            }

            std::vector<int> ZigZagTraversal() {
                int N = 17 + 4 * version;
                bool isDirectionUp = true;
                std::vector<int> modules;
                for (int i = N - 1; i >= 0; i = i - 2) {
                    if (i == 6) {
                        i--;
                    }
                    if (isDirectionUp) {
                        for (int j = N - 1; j >= 0; j--) {
                            if (isDataModule(j, i)) {
                                if (CheckMaskCondition(j, i)) modules.push_back(qrcode[j][i]^1);
                                else modules.push_back(qrcode[j][i]);
                            }
                            if (isDataModule(j, i-1)) {
                                if (CheckMaskCondition(j, i-1)) modules.push_back(qrcode[j][i-1]^1);
                                else modules.push_back(qrcode[j][i-1]);
                            }
                        }
                    } else {
                        for (int j = 0; j < N; j++) {
                            if (isDataModule(j, i)) {
                                if (CheckMaskCondition(j, i)) modules.push_back(qrcode[j][i]^1);
                                else modules.push_back(qrcode[j][i]);
                            }
                            if (isDataModule(j, i-1)) {
                                if (CheckMaskCondition(j, i-1)) modules.push_back(qrcode[j][i-1]^1);
                                else modules.push_back(qrcode[j][i-1]);
                            }
                        }
                    }
                    isDirectionUp = !isDirectionUp;
                }
                return modules;
            }

            datacodeword DeInterleave(std::vector<uint8_t> rawBytes) {
                std::vector<int> deInterleavedData;
                int nBytesDataTotal = errorCorrectionInfoTable[version][errorCorrectionLvl][0];
                int nBytesErrorPerBlk = errorCorrectionInfoTable[version][errorCorrectionLvl][1];
                int nBlkGrp1 = errorCorrectionInfoTable[version][errorCorrectionLvl][2];
                int nBytesDataGrp1 = errorCorrectionInfoTable[version][errorCorrectionLvl][3];
                int nBlkGrp2 = errorCorrectionInfoTable[version][errorCorrectionLvl][4];
                int nBytesDataGrp2 = errorCorrectionInfoTable[version][errorCorrectionLvl][5];
                
                int nBytes = rawBytes.size();
                if (nBytes != nBytesDataTotal + nBytesErrorPerBlk * (nBlkGrp1 + nBlkGrp2)) {
                    std::cout << "Extracted no of bytes NOT matching format\n";
                    throw std::runtime_error("Decoding failure in Deinterleave: code 1");

                    return (datacodeword){};
                }
                // std::cout << "Extracted no of bytes matching format, starting de-interleaving\n";

                int nGrps = (nBlkGrp2 == 0) ? 1: 2;
                std::vector<std::vector<std::vector<uint8_t>>> GrpBlockByteArrangement(nGrps);
                
                GrpBlockByteArrangement[0] = std::vector<std::vector<uint8_t>> (nBlkGrp1, std::vector<uint8_t> (nBytesDataGrp1 + nBytesErrorPerBlk));

                if (nGrps == 2)
                    GrpBlockByteArrangement[1] = std::vector<std::vector<uint8_t>> (nBlkGrp2, std::vector<uint8_t> (nBytesDataGrp2 + nBytesErrorPerBlk));

                int rawIndex = 0;
                int blkLen1 = nBytesDataGrp1;
                int blkLen2 = (nBlkGrp2 == 0) ? 0 : nBytesDataGrp2;
                int maxLen = std::max(blkLen1, blkLen2);
                // Data bytes
                for (int i = 0; i < maxLen; i++) {
                    if (i < blkLen1) {
                        for (int j = 0; j < nBlkGrp1; j++) {
                            GrpBlockByteArrangement[0][j][i] = rawBytes[rawIndex];
                            rawIndex++;
                        }
                    }
                    if (i < blkLen2) {
                        for (int j = 0; j < nBlkGrp2; j++) {
                            GrpBlockByteArrangement[1][j][i] = rawBytes[rawIndex];
                            rawIndex++;
                        }
                    }
                }
                // Error bytes
                for (int i = 0; i < nBytesErrorPerBlk; i++) {
                    for (int j = 0; j < nBlkGrp1; j++) {
                        GrpBlockByteArrangement[0][j][blkLen1 + i] = rawBytes[rawIndex];
                        rawIndex++;
                    }
                    for (int j = 0; j < nBlkGrp2; j++) {
                        GrpBlockByteArrangement[1][j][blkLen2 + i] = rawBytes[rawIndex];
                        rawIndex++;
                    }
                }

                if (rawBytes.size() == rawIndex) {
                    return GrpBlockByteArrangement;
                } else {
                    std::cout << "Error in deinterleaving\n";
                    return (datacodeword) {};
                }
            }

            int GaloisFieldMult(int a, int b) {
                int result = 0;
                while (b != 0) {
                    if ((b & 1) != 0) result = result ^ a;
                    bool highBit = (a & 0x80) != 0;
                    a = (a << 1) & 0xFF;
                    if (highBit) a = a ^ 0x1D;
                    b = b >> 1;
                }
                return result;
            }

            int GaloisFieldExp(int b, int e) {
                int result = 1;
                for (int i = 0; i < e; i++) {
                    result = GaloisFieldMult(result, b);
                }
                return result;
            }

            std::vector<int> CalculateSyndrome(std::vector<uint8_t> blk, int nBytesError) {
                std::vector<int> syndromes;

                for (int i = 0; i < nBytesError; i++) {
                    int z = GaloisFieldExp(ALPHA, i);
                    int value = 0;
                    for (auto& byte : blk) {
                        value = GaloisFieldMult(value, z) ^ byte;
                    }
                    syndromes.push_back(value);
                }

                return syndromes;
            }

            std::vector<int> BerlekampMassey(const std::vector<int>& S) {
                int n = S.size();
                std::vector<int> C(n + 1, 0), B(n + 1, 0);
                C[0] = 1; B[0] = 1;
                int L = 0, m = 1, b = 1;

                for (int k = 0; k < n; k++) {
                    int d = S[k];
                    for (int i = 1; i <= L; i++)
                        d ^= GaloisFieldMult(C[i], S[k - i]);

                    if (d == 0) { m++; continue; }

                    std::vector<int> T = C;
                    int coef = GaloisFieldMult(d, GaloisFieldExp(b, 254));
                    for (int i = 0; i + m <= n; i++)
                        C[i + m] ^= GaloisFieldMult(coef, B[i]);

                    if (2 * L <= k) {
                        L = k + 1 - L;
                        B = T;
                        b = d;
                        m = 1;
                    } else {
                        m++;
                    }
                }
                C.resize(L + 1);
                return C;
            }

            std::vector<int> CheinSearch(std::vector<int> errorLocator, int blkLen) {
                std::vector<int> errorPositions;
                for (int pos = 0; pos < blkLen; pos++) {
                    int power = blkLen - 1 - pos;
                    int x = GaloisFieldExp(2, (255 - power % 255) % 255);
                    int value = 0;
                    for (int i = errorLocator.size() - 1; i >= 0; i--) {
                        value = GaloisFieldMult(value, x) ^ errorLocator[i];
                    }
                    if (value == 0) {
                        errorPositions.push_back(pos);
                    }
                }
                return errorPositions;
            }

            std::vector<int> Forney(const std::vector<int>& syndromes, const std::vector<int>& errorLocator, const std::vector<int>& errorPositions, int blkLen) {
                int e = static_cast<int>(syndromes.size());
                int L = static_cast<int>(errorLocator.size()) - 1;
                if (static_cast<int>(errorPositions.size()) != L) {
                    throw std::runtime_error("Error position count mismatch");
                }

                std::vector<int> omega(e, 0);
                for (int k = 0; k < e; k++) {
                    for (int i = 0; i <= L && i <= k; i++) {
                        omega[k] ^= GaloisFieldMult(
                            errorLocator[i],
                            syndromes[k - i]
                        );
                    }
                }

                std::vector<int> errorMagnitudes;
                for (int pos : errorPositions) {
                    if (pos < 0 || pos >= blkLen) throw std::runtime_error("Invalid error position");

                    int power = blkLen - 1 - pos;
                    int X = GaloisFieldExp(2, power % 255);
                    int x = GaloisFieldExp(2, (255 - power % 255) % 255);
                    int omegaValue = 0;
                    for (int i = e - 1; i >= 0; i--) omegaValue = GaloisFieldMult(omegaValue, x) ^ omega[i];
                    int derivativeValue = 0;
                    for (int i = L; i >= 1; i--) {
                        derivativeValue = GaloisFieldMult(derivativeValue, x);
                        if (i % 2 == 1) derivativeValue ^= errorLocator[i];
                    }
                    if (derivativeValue == 0) throw std::runtime_error("Zero locator derivative; decoding failed");

                    int inverseDerivative = GaloisFieldExp(derivativeValue, 254);
                    int magnitude = GaloisFieldMult(X, GaloisFieldMult(omegaValue, inverseDerivative));
                    errorMagnitudes.push_back(magnitude);
                }

                return errorMagnitudes;
            }

            datacodeword ReedSolErrorCorrection(datacodeword dataCodeWord) {
                for (auto& grp : dataCodeWord) {
                    for (auto& blk : grp) {
                        int blkLen = blk.size();
                        int nBytesError = errorCorrectionInfoTable[version][errorCorrectionLvl][1];

                        // Calculate and check syndromes
                        std::vector<int> syndromes = CalculateSyndrome(blk, nBytesError);
                        bool isCleanBlk = true;
                        for (int i = 0; i < syndromes.size(); i++) {
                            if (syndromes[i] != 0) {
                                isCleanBlk = false;
                                break;
                            } 
                        }
                        if (isCleanBlk == true) continue;

                        // Find the error locations using the syndromes
                        std::vector<int> errorLocator = BerlekampMassey(syndromes);
                        std::vector<int> errorPositions = CheinSearch(errorLocator, blkLen);
                        if (errorLocator.size() - 1 != errorPositions.size()) {
                            std::cout << "Decoding Failure\n";
                            throw std::runtime_error("Decoding failure in ReedSol: code 1");
                            continue;
                        }

                        // Find error magnitudes
                        std::vector<uint8_t> originalBlock = blk;
                        std::vector<int> errorMagnitudes;

                        try {
                            errorMagnitudes = Forney(syndromes, errorLocator, errorPositions, blkLen);
                        } catch (const std::runtime_error& e) {
                            std::cerr << "Decoding failure: " << e.what() << "\n";
                            throw std::runtime_error("Decoding failure in ReedSol: code 2");
                            continue;
                        }

                        // Correct bytes with errors
                        for (size_t i = 0; i < errorPositions.size(); i++) {
                            int pos = errorPositions[i];
                            int magnitude = errorMagnitudes[i];
                            blk[pos] ^= static_cast<uint8_t>(magnitude);
                        }

                        // Verification
                        std::vector<int> correctedSyndromes = CalculateSyndrome(blk, nBytesError);
                        bool hasDecodingFailed = false;

                        for (int syndrome : correctedSyndromes) {
                            if (syndrome != 0) {
                                hasDecodingFailed = true;
                                break;
                            }
                        }
                        if (hasDecodingFailed) {
                            blk = originalBlock;    
                            std::cerr << "Decoding failure: nonzero syndromes after correction\n";
                            throw std::runtime_error("Decoding failure in ReedSol: code 3");
                        }
                    }
                }
                return dataCodeWord;
            }

            int GetCountWidth(int mode) {
                if (version >= 1 && version <= 9) {
                    if (mode == 1) return 10;  
                    if (mode == 2) return 9;   
                    if (mode == 4) return 8;
                }
                else if (version >= 10 && version <= 26) {
                    if (mode == 1) return 12;
                    if (mode == 2) return 11;
                    if (mode == 4) return 16;
                }
                else if (version >= 27 && version <= 40) {
                    if (mode == 1) return 14;
                    if (mode == 2) return 13;
                    if (mode == 4) return 16;
                }
                throw std::runtime_error("Decoding failure in GetCountWidth: code 1");

            }

            int ReadBits(const std::vector<int>& bits, size_t& position, int count) {
                int value = 0;
                // FIX (found by verification): the bounds check used to sit inside the loop and compare position + count,
                // with position already advanced, so a field that ends exactly at the last data bit was rejected.
                if (position + count > bits.size()) throw std::runtime_error("Decoding failure in ReadBits: code 1");
                for (int i = 0; i < count; i++) {
                    value = (value << 1) | bits[position];
                    position++;
                }
                return value;
            }

            std::string DecodeNumeric(const std::vector<int>& bits, size_t& position, int count) {
                std::string output;
                while (count >= 3) {
                    int value = ReadBits(bits, position, 10);
                    if (value >= 1000) throw std::runtime_error("Decoding failure: numeric group out of range");   // FIX (explicit; was an accidental length_error)
                    std::string digits = std::to_string(value);
                    output += std::string(3 - digits.length(), '0') + digits;
                    count -= 3;
                }

                if (count == 2) {
                    int value = ReadBits(bits, position, 7);
                    if (value >= 100) throw std::runtime_error("Decoding failure: numeric group out of range");   // FIX (explicit; was an accidental length_error)
                    std::string digits = std::to_string(value);
                    output += std::string(2 - digits.length(), '0') + digits;
                }
                else if (count == 1) {
                    int value = ReadBits(bits, position, 4);
                    if (value >= 10) throw std::runtime_error("Decoding failure: numeric digit out of range");   // FIX (found by verification: 10..15 was printed as "10".."15")
                    output += std::to_string(value);
                }
                return output;
            }

            std::string DecodeAlphanumeric(const std::vector<int>& bits, size_t& position, int count) {
                const std::string characterSet = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ $%*+-./:";
                std::string output;
                while (count >= 2) {
                    int value = ReadBits(bits, position, 11);
                    // FIX (found by verification): a pair value >= 45*45 is malformed (spec: payload failure)
                    if (value >= 45 * 45) throw std::runtime_error("Decoding failure: alphanumeric pair out of range");
                    int a = value / 45;
                    int b = value % 45;
                    output += characterSet[a];
                    output += characterSet[b];
                    count -= 2;
                }

                if (count == 1) {
                    int value = ReadBits(bits, position, 6);
                    if (value >= 45) throw std::runtime_error("Decoding failure: alphanumeric character out of range");   // FIX (found by verification)
                    output += characterSet[value];
                }

                return output;
            }

            std::string DecodeByte(const std::vector<int>& bits, size_t& position, int count) {
                std::string output;
                for (int i = 0; i < count; i++) {
                    int value = ReadBits(bits, position, 8);
                    output += static_cast<char>(value);
                }

                return output;
            }

            std::string ParsePayload(const datacodeword& dataCodeWord) {
                std::vector<int> bits;
                int nBytesDataGrp1 = errorCorrectionInfoTable[version][errorCorrectionLvl][3];
                int nBytesDataGrp2 = errorCorrectionInfoTable[version][errorCorrectionLvl][5];

                for (const auto& block : dataCodeWord[0]) {
                    if (block.size() < nBytesDataGrp1) throw std::runtime_error("Invalid Group 1 block");
                    for (int i = 0; i < nBytesDataGrp1; i++) {
                        for (int j = 7; j >= 0; j--) {
                            bits.push_back((block[i] >> j) & 1);
                        }
                    }
                }

                if (dataCodeWord.size() > 1) {
                    for (const auto& block : dataCodeWord[1]) {
                        if (block.size() < nBytesDataGrp2) throw std::runtime_error("Invalid Group 2 block");
                        for (int i = 0; i < nBytesDataGrp2; i++) {
                            for (int j = 7; j >= 0; j--) {
                                bits.push_back((block[i] >> j) & 1);
                            }
                        }
                    }
                }

                size_t position = 0;
                std::string message;
                while (bits.size() - position >= 4) {
                    int mode = ReadBits(bits, position, 4);
                    if (mode == 0) break;
                    int countWidth = GetCountWidth(mode);
                    int count = ReadBits(bits, position, countWidth);
                    if (mode == 1) message += DecodeNumeric(bits, position, count);
                    else if (mode == 2) message += DecodeAlphanumeric(bits, position, count);
                    else if (mode == 4) message += DecodeByte(bits, position, count);
                    else throw std::runtime_error("Unsupported QR segment mode");
                }

                return message;
            }
            
        public:
            Decoder(int version, std::vector<std::vector<int>> qrcode): version(version), qrcode(qrcode) {}

            void Decode() {
                GenerateFormatInfoTable();
                SetDataMaskMap();
                std::pair<std::vector<int>, std::vector<int>> formatBitCopies;
                formatBitCopies = GetFormatBits();

                int minDistFirstCopy = INT_MAX, minDistSecondCopy = INT_MAX;
                int valFirst, valSecond;
                for (int i = 0; i < 32; i++) {
                    int tmp = GetHammingDist(formatBitCopies.first, formatInfoTable[i]);
                    if (minDistFirstCopy > tmp) {
                        minDistFirstCopy = tmp;
                        valFirst = i;
                    }
                    tmp = GetHammingDist(formatBitCopies.second, formatInfoTable[i]);
                    if (minDistSecondCopy > tmp) {
                        minDistSecondCopy = tmp;
                        valSecond = i;
                    }
                }

                
                if (minDistFirstCopy > 3 && minDistSecondCopy > 3) {
                    std::cout << "Error: Read cannot be trusted\n";
                    return;
                }
                
                int formatInfo = (minDistFirstCopy > minDistSecondCopy) ? valSecond : valFirst;
                std::cerr << "v=" << version << " ecl=" << errorCorrectionLvl << " mask=" << mask << "\n";
                int ecl = formatInfo >> 3;          // error correcting level
                int mn = (formatInfo & 7);          // mask number
                
                const int eclMap[] = {1, 0, 3, 2};
                errorCorrectionLvl = eclMap[ecl];
                mask = mn;
                
                std::vector<int> dataModules = ZigZagTraversal();
                
                std::vector<uint8_t> dataBytes;
                for (int i = 0; i + 8 <= dataModules.size(); i=i+8) {
                    uint8_t byte = 0;
                    // if (i + 8 > dataModules.size()) break;
                    for (int j = i; j < i+8; j++) {
                        byte = (byte << 1) | (dataModules[j] & 1);
                    }
                    dataBytes.push_back(byte);
                }
                
                datacodeword dataCodeWord = DeInterleave(dataBytes);
                datacodeword correctedDataCodeWord = ReedSolErrorCorrection(dataCodeWord);
                std::string data = ParsePayload(correctedDataCodeWord);

                std::cout << "Decoded message: " << data << "\n";
                
                // for debugging only
                // For debugging onlly
                // std::cout << "first copy : dist = " << minDistFirstCopy << "; index = " << valFirst << ";\n";
                // std::cout << "second copy: dist = " << minDistSecondCopy << "; index = " << valSecond << ";\n";

                // std::cout << "Error level: " << ecl << "\n";
                // std::cout << "Mask Number: " << mn << "\n";
                
                // int N = 17 + 4 * version;
                // for (int i = 0; i < N; i++) {
                //     for (int j = 0; j < N; j++) {
                //         std::cout << map[i][j] << " ";
                //     }
                //     std::cout << "\n";
                // }
                
                // std::cout << "Data len: " << dataModules.size() << "\n";

                // for (int i = 0; i < dataModules.size(); i++) 
                //     std::cout << dataModules[i];

                // std::cout << "\nNo of bytes: " << dataBytes.size() << "\n";
                // for (int i = 0; i < dataBytes.size(); i++) 
                //     std::cout << static_cast<int>(dataBytes[i]) << " ";
                // std::cout << "\n";

                // std::cou`

            }

            void PrintFormatInfoTable() {
                for (int i = 0; i < 32; i++) {
                    std::cout << i << ": ";
                    for (int j = 0; j < 15; j++) {
                        std::cout << formatInfoTable[i][j];
                    }
                    std::cout << "\n";
                }
            }
    };

    // For debugging only
    void printQr(std::vector<std::vector<int>> qrcode) {
        for (int r = 0; r < qrcode.size(); r++) {
            for (int c = 0; c < qrcode[0].size(); c++) {
                std::cout << qrcode[r][c] << " ";
            }
            std::cout << "\n";
        }
    }



    int main() {
        // contains the qrcode in 1s and 0s as a matrix.
        std::vector<std::vector<int>> qrcode;
        std::string row1;

        std::cin >> row1;

        // Check version using the first row from input
        int N = row1.size();
        if ((N - 17) % 4 != 0) {
            std::cout << "N not matching any v: Fail\n";
            return 1;
        } 
        
        int v = (N - 17) / 4;
        if (v < 1 || v > 40) {
            std::cout << "N not matching any v: Fail\n";
            return 1;
        }
        // std::cout << "Version is " << v << "\n";

        // Insert the first row to the matrix
        std::vector<int> r(N);
        for (int i = 0; i < N; i++) r[i] = row1[i] - '0';
        qrcode.push_back(r);

        // Read all other rows
        for (int i = 1; i < N; i++) {
            std::string row;
            std::cin >> row;
            std::vector<int> r(N);
            for (int j = 0; j < N; j++) {
                r[j] = row[j] - '0';
            }
            qrcode.push_back(r);
        }

        // printQr(qrcode);

        // Decoding 
        Decoder decoder(v, qrcode);
        try {
            decoder.Decode();
        } catch (const std::exception& e) {
            std::cout << "Decode failed: " << e.what() << "\n";
            return 1;
        }
        // decoder.PrintFormatInfoTable();

        return 0;
    }