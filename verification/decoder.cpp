/* what this decoder does
- Find the version v from the side length N. If N != 17 + 4v, fail.
- 

*/

#include <iostream>
#include <vector>
#include <string>

class Decoder {
    public:
        void Decode(std::vector<std::vector<int>> qrcode) {

        }
};


int main() {
    std::vector<std::vector<int>> qrcode;
    std::string row1;

    std::cin >> row1;

    // Check version
    int N = row1.size();
    if ((N - 17) % 4 != 0) {
        std::cout << "N not matching any v: Fail\n";
        return 1;
    } 
    
    int v = (N - 17) / 4;
    std::cout << "Version is " << v << "\n";

    return 0;
}