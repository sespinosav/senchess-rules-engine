fn main() {
    for line in std::io::stdin().lines().map_while(Result::ok) {
        println!("{}", senchess_rules_engine::evaluate(&line).1)
    }
}
