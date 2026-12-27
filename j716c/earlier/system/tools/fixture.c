/* Own offline fixture for the decompiler connection. */
__attribute__((noinline)) int next_cost(int used,int jobs){ return (used+3)*jobs+7; }
int main(void){return next_cost(5, 2);}
